#!/usr/bin/env python3
"""Trains the network on VisA. Usage: train.py <VisA folder> <output folder> [epochs]"""

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import keras
import numpy as np
import tensorflow as tf

import data
import measure
from model import CELLS, STEP, build, with_outputs

SEED = 95
BATCH, FAULTY = 16, 11        # pictures per step, and how many of them have a fault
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
    root, out = Path(sys.argv[1]), Path(sys.argv[2])
    epochs = int(sys.argv[3]) if len(sys.argv) > 3 else 80
    out.mkdir(parents=True, exist_ok=True)
    keras.utils.set_random_seed(SEED)

    train, val = data.load(root, "train"), data.load(root, "val")
    faulty, good = [p for p in train if len(p[2])], [p for p in train if not len(p[2])]
    print(f"train {len(faulty)} faulty + {len(good)} good, val {sum(len(p[2]) > 0 for p in val)} faulty of {len(val)}")
    val_input = [data.network_input(frame, boxes) for _, frame, boxes in val]
    val_images = np.stack([image for image, _ in val_input]).astype(np.float32) / 127.5 - 1

    def sample(seed):
        rng = np.random.default_rng((SEED, seed))
        source = faulty if seed % BATCH < FAULTY else good
        _, frame, boxes = source[rng.integers(len(source))]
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
                boxes, scores = full.predict(val_images, batch_size=32, verbose=0)
                found = [measure.decode(b, s) for b, s in zip(boxes, scores)]
                result = measure.summary(found, [b for _, b in val_input])
                print(f"epoch {epoch + 1}: loss {total / STEPS:.3f}  " + measure.text(result), flush=True)
                if result["map50"] >= best:
                    best = result["map50"]
                    model.save(out / "best.keras")
                for variable, value in zip(model.trainable_variables, kept):
                    variable.assign(value)


if __name__ == "__main__":
    assert CELLS == 1200
    main()
