#!/usr/bin/env python3
"""Trains the network on circuit boards with real faults and on chips with generated ones.

Usage: train.py <VisA folder> <chip photographs> <output folder> [epochs]
"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import keras
import numpy as np
import tensorflow as tf

import chips
import data
import measure
from model import CELLS, STEP, build, with_outputs

SEED = 95
# Pictures per step: boards with and without a fault, then chips with and without one
PARTS = (5, 2, 7, 2)
BATCH = sum(PARTS)
STEPS = 60


def targets(boxes):
    """Cells near the centre of a fault look for it: class scores, box values and which cells count."""
    rows, columns = data.HEIGHT // STEP, data.WIDTH // STEP
    score, box = np.zeros((rows, columns, len(data.CLASSES)), np.float32), np.zeros((rows, columns, 4), np.float32)
    used, ignore = np.zeros((rows, columns), np.float32), np.zeros((rows, columns), np.float32)
    y, x = np.mgrid[0:rows, 0:columns] * STEP + STEP / 2
    for kind, left, top, right, bottom in sorted(boxes.tolist(), key=lambda b: -(b[3] - b[1]) * (b[4] - b[2])):
        cx, cy, w, h = (left + right) / 2, (top + bottom) / 2, right - left, bottom - top
        reach_x, reach_y = max(min(w * 0.3, 1.5 * STEP), STEP * 0.75), max(min(h * 0.3, 1.5 * STEP), STEP * 0.75)
        near = (abs(x - cx) <= reach_x) & (abs(y - cy) <= reach_y)
        ignore[(x > left) & (x < right) & (y > top) & (y < bottom)] = 1
        score[near] = 0
        score[near, int(kind)] = 1
        box[near] = np.stack([(cx - x) / STEP, (cy - y) / STEP, np.full_like(x, w / STEP), np.full_like(x, h / STEP)],
                             -1)[near]
        used[near] = 1
    return score, box, used, np.maximum(ignore - used, 0)


def corners(raw):
    half = tf.nn.relu(raw[..., 2:]) / 2
    return raw[..., :2] - half, raw[..., :2] + half


def loss_of(logits, raw, score, box, used, ignore):
    probability = tf.sigmoid(logits)
    cross = tf.nn.sigmoid_cross_entropy_with_logits(score, logits)
    hit = score * probability + (1 - score) * (1 - probability)
    focal = (score * 0.3 + (1 - score) * 0.7) * tf.square(1 - hit) * cross * (1 - ignore[..., None])
    count = tf.maximum(tf.reduce_sum(used), 1.0)

    (a0, a1), (b0, b1) = corners(raw), corners(box)
    shared = tf.reduce_prod(tf.nn.relu(tf.minimum(a1, b1) - tf.maximum(a0, b0)), -1)
    total = tf.reduce_prod(a1 - a0, -1) + tf.reduce_prod(b1 - b0, -1) - shared
    hull = tf.reduce_prod(tf.maximum(a1, b1) - tf.minimum(a0, b0), -1)
    iou = shared / (total + 1e-6) - (hull - total) / (hull + 1e-6)
    size = tf.reduce_mean(tf.abs(raw - box), -1)
    return 4 * tf.reduce_sum(focal) / count + tf.reduce_sum(used * (1 - iou + 0.1 * size)) / count


def main():
    root, photos, out = (Path(argument) for argument in sys.argv[1:4])
    epochs = int(sys.argv[4]) if len(sys.argv) > 4 else 100
    out.mkdir(parents=True, exist_ok=True)
    keras.utils.set_random_seed(SEED)

    train, val = data.load(root, "train"), data.load(root, "val")
    faulty, good = [p for p in train if len(p[2])], [p for p in train if not len(p[2])]
    packages, package_val = chips.load(photos, "train"), chips.fixed(chips.load(photos, "val"))
    print(f"boards: {len(faulty)} faulty + {len(good)} good, val {len(val)}. "
          f"Chips: {len(packages)}, val {len(package_val)} pictures")
    checks = []
    for name, pictures in (("boards", val), ("chips", package_val)):
        ready = [data.network_input(frame, boxes) for _, frame, boxes in pictures]
        checks.append((name, np.stack([image for image, _ in ready]).astype(np.float32) / 127.5 - 1,
                       [boxes for _, boxes in ready]))

    def sample(seed):
        rng = np.random.default_rng((SEED, seed))
        part = int(np.searchsorted(np.cumsum(PARTS), seed % BATCH, side="right"))
        if part < 2:
            source = good if part else faulty
            _, frame, boxes = source[rng.integers(len(source))]
        else:
            frame, boxes = chips.sample(packages, rng, part == 2)
        image, boxes = data.network_input(frame, boxes, data.random_change(rng))
        return (data.random_colour(image, rng).astype(np.float32) / 127.5 - 1, *targets(boxes))

    model = build()
    rate = keras.optimizers.schedules.CosineDecay(1e-4, epochs * STEPS, warmup_target=2e-3, warmup_steps=3 * STEPS)
    optimiser = keras.optimizers.AdamW(rate, weight_decay=1e-3, clipnorm=5.0, use_ema=True, ema_momentum=0.995)

    @tf.function
    def step(images, *wanted):
        with tf.GradientTape() as tape:
            loss = loss_of(*model(images, training=True), *wanted)
        optimiser.apply(tape.gradient(loss, model.trainable_variables), model.trainable_variables)
        return loss

    best = -1.0
    with ThreadPoolExecutor(4) as pool:
        for epoch in range(epochs):
            total = 0.0
            for index in range(STEPS):
                first = (epoch * STEPS + index) * BATCH
                batch = list(pool.map(sample, range(first, first + BATCH)))
                total += float(step(*(np.stack(part) for part in zip(*batch))))
            if epoch % 5 == 4 or epoch == epochs - 1:
                kept = [v.numpy() for v in model.trainable_variables]
                optimiser.finalize_variable_values(model.trainable_variables)      # the averaged weights
                full = with_outputs(model)
                marks = []
                for name, images, wanted in checks:
                    boxes, scores = full.predict(images, batch_size=32, verbose=0)
                    result = measure.summary([measure.decode(b, s) for b, s in zip(boxes, scores)], wanted)
                    print(f"epoch {epoch + 1}: loss {total / STEPS:.3f}  {name} " + measure.text(result), flush=True)
                    marks.append(result["map50"] + result["auc"])
                if sum(marks) >= best:
                    best = sum(marks)
                    model.save(out / "best.keras")
                for variable, value in zip(model.trainable_variables, kept):
                    variable.assign(value)


if __name__ == "__main__":
    assert CELLS == 1200
    main()
