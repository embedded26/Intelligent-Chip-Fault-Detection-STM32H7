#!/usr/bin/env python3
"""Converts a trained network to int8, measures it and writes the files in model/.

Usage: export.py <network.keras> <VisA folder> <chip photographs> <output folder> [libcfd.so]

The accuracy is that of the complete path: a camera frame in RGB565, the C library before and after the
network, and the int8 network. It comes from the parts 'test', which are not used for the training.
"""

import ctypes
import json
import sys
import tempfile
import zlib
from pathlib import Path

import cv2
import keras
import numpy as np
import tensorflow as tf

import chips
import data
import measure
from model import with_outputs
from plan_memory import plan

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import test_reference as c  # noqa: E402  (the C structures)

SAMPLES = 300           # pictures that set the int8 ranges
FALSE_ALARMS = 0.05     # share of good pictures of 'val' that may be reported, for boards and for chips
LOWEST, OVERLAP = 0.02, 0.45
NEVER = 2.0             # no score reaches this
PICTURES = 24           # of each chip without a fault, and as many with one
SMALL_WIDTH = 320       # frames of the test program, so that they fit into the flash


def convert(network, root, photos):
    rng = np.random.default_rng(95)
    boards, packages = data.load(root, "train"), chips.load(photos, "train")
    train = [boards[index][1:] for index in rng.permutation(len(boards))[:SAMPLES // 2]]
    train += [chips.sample(packages, rng, index % 2 == 0) for index in range(SAMPLES // 2)]

    def pictures():
        for frame, boxes in train:
            image, _ = data.network_input(frame, boxes)
            yield [image[None].astype(np.float32) / 127.5 - 1]

    with tempfile.TemporaryDirectory() as folder:
        with_outputs(network, fixed=True).export(folder, verbose=False)
        converter = tf.lite.TFLiteConverter.from_saved_model(folder)
        converter.optimizations = [tf.lite.Optimize.DEFAULT]
        converter.representative_dataset = pictures
        converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
        converter.inference_input_type = converter.inference_output_type = tf.int8
        return converter.convert()


def rgb565(frame):
    red, green, blue = (frame[..., i].astype(np.uint16) for i in range(3))
    return red >> 3 << 11 | green >> 2 << 5 | blue >> 3


class Inspection:
    """The complete path on the PC. The reference kernels return the same bytes as the ones on the chip."""

    def __init__(self, content, library, reference=False):
        kind = tf.lite.experimental.OpResolverType
        self.run = tf.lite.Interpreter(model_content=content, num_threads=2,
                                       experimental_op_resolver_type=kind.BUILTIN_REF if reference else kind.AUTO)
        self.run.allocate_tensors()
        self.input = self.run.get_input_details()[0]
        # Boxes and scores have the same shape. Scores end at 1, so their step is the smaller one
        self.scores, self.boxes = sorted(self.run.get_output_details(), key=lambda item: item["quantization"][0])
        self.c = ctypes.CDLL(library)
        self.c.cfd_preprocess_rgb565.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(c.Letterbox),
                                                 c.Quant, ctypes.c_void_p, ctypes.c_size_t]
        self.c.cfd_postprocess.argtypes = [ctypes.POINTER(c.Output), ctypes.POINTER(c.Letterbox), c.Limits,
                                           ctypes.c_void_p, ctypes.c_uint32]

    def __call__(self, frame, confidence, most):
        """Returns the faults, and the bytes at the input and the outputs of the network."""
        pixels = np.ascontiguousarray(rgb565(frame))
        height, width = pixels.shape
        fit = c.Letterbox()
        assert self.c.cfd_letterbox_init(ctypes.byref(fit), width, height, data.WIDTH, data.HEIGHT) == 0
        # The network counts pixels from -1 to 1, the library from 0 to 1
        scale, zero = self.input["quantization"]
        quant = c.Quant(scale / 2, zero - int(1 / scale + 0.5))
        image = np.zeros((1, data.HEIGHT, data.WIDTH, 3), np.int8)
        assert self.c.cfd_preprocess_rgb565(pixels.ctypes.data, width, ctypes.byref(fit), quant, image.ctypes.data,
                                            image.size) == 0
        self.run.set_tensor(self.input["index"], image)
        self.run.invoke()
        boxes, scores = (self.run.get_tensor(item["index"]).tobytes() for item in (self.boxes, self.scores))
        output = c.Output(boxes, scores, self.boxes["shape"][2], len(data.CLASSES),
                          *(c.Quant(*item["quantization"]) for item in (self.boxes, self.scores)))
        faults = (c.Fault * most)()
        count = self.c.cfd_postprocess(ctypes.byref(output), ctypes.byref(fit), c.Limits(confidence, OVERLAP),
                                       faults, most)
        assert count >= 0
        return faults[:count], image.tobytes(), boxes, scores


def rows(faults):
    return np.array([(f.class_id, f.score, f.left, f.top, f.right, f.bottom) for f in faults],
                    np.float32).reshape(-1, 6)


def limits_of(good, known):
    """Lowest score to report, for each kind of fault. Each known kind gets the same share of false alarms.
    A kind without an example cannot be judged, so it is never reported."""
    top = np.array([[f[f[:, 0] == kind, 1].max(initial=0) for kind in range(len(data.CLASSES))] for f in good])
    top[:, ~known] = 0
    for share in np.arange(FALSE_ALARMS, 0, -0.0005):
        limits = np.maximum(np.ceil(100 * np.quantile(top, 1 - share, axis=0)) / 100, 0.05)
        if (top >= limits).any(1).mean() <= FALSE_ALARMS:
            break
    return np.where(known, limits, NEVER)


def main():
    path, root, photos, out = (Path(argument) for argument in sys.argv[1:5])
    library = sys.argv[5] if len(sys.argv) > 5 else str(ROOT / "build/libcfd.so")
    out.mkdir(parents=True, exist_ok=True)
    content = plan(convert(keras.models.load_model(path), root, photos))
    (out / "faults.tflite").write_bytes(content)
    print(f"{len(content)} bytes")

    inspect = Inspection(content, library)
    result, seen, limits = {}, {}, {}
    for part in ("val", "test"):
        packages = chips.fixed(chips.load(photos, part), PICTURES)
        for name, pictures in (("boards", data.load(root, part)), ("chips", packages)):
            found = [rows(inspect(frame, LOWEST, 128)[0]) for _, frame, _ in pictures]
            if part == "val":
                known = np.isin(np.arange(len(data.CLASSES)), np.concatenate([boxes for *_, boxes in pictures])[:, 0])
                limits[name] = limits_of([f for f, picture in zip(found, pictures) if not len(picture[2])], known)
            for faults in found:        # from 1 on, a fault is reported
                faults[:, 1] /= limits[name][faults[:, 0].astype(int)]
            found = [f[np.argsort(-f[:, 1], kind="stable")] for f in found]
            seen[part, name] = pictures, found, np.array([f[0, 1] if len(f) else 0.0 for f in found])
    for (part, name), (pictures, found, highest) in seen.items():
        wanted = [boxes for _, _, boxes in pictures]
        own = measure.summary(found, wanted)
        faulty = np.array([len(b) > 0 for b in wanted])
        reported = highest >= 1
        result[f"{part} {name}"] = {
            "good": int((~faulty).sum()), "good reported": int(reported[~faulty].sum()),
            "faulty": int(faulty.sum()), "faulty reported": int(reported[faulty].sum()),
            "auc": round(own["auc"], 3), "map50": round(own["map50"], 3), "map30": round(own["map30"], 3),
            "ap50": {n: round(value, 3) for n, value in zip(data.CLASSES, own["ap50"]) if value == value},
        }
        if name == "chips":
            result[f"{part} {name}"]["reported by kind"] = {
                n: [int(reported[own_kind].sum()), int(own_kind.sum())] for k, n in enumerate(data.CLASSES)
                if (own_kind := np.array([len(b) > 0 and b[0, 0] == k for b in wanted])).any()}
        print(part, name, json.dumps(result[f"{part} {name}"]), flush=True)
    result["limits"] = {name: dict(zip(data.CLASSES, values.tolist())) for name, values in limits.items()}
    (out / "accuracy.json").write_text(json.dumps(result, indent=1) + "\n", encoding="ascii")
    names = ", ".join(f'"{name}"' for name in data.CLASSES)
    (out / "network.h").write_text(
        "/* Written by training/export.py */\n"
        f"#define NETWORK_LABELS {names}\n"
        "/* Lowest score to report, for each kind of fault */\n"
        + "".join(f"#define NETWORK_LIMITS_{name.upper()} {', '.join(f'{v:.2f}f' for v in values)}\n"
                  for name, values in limits.items()) +
        f"#define NETWORK_SIZE {len(content)}u\n#define NETWORK_CRC32 0x{zlib.crc32(content):08x}u\n", encoding="ascii")

    # Two frames for the test on the emulated chip: the faulty package with the best score, and the first good one
    # (the last pictures above are the chips of the part 'test')
    order = np.argsort(-np.where(faulty, highest, -1), kind="stable")
    reference = Inspection(content, library, reference=True)
    lines, sources = [], []
    for name, index in (("faulty", order[0]), ("good", int(np.argmax(~faulty & (highest < 1))))):
        source, frame, _ = pictures[index]
        height = round(frame.shape[0] * SMALL_WIDTH / frame.shape[1])
        frame = cv2.resize(frame, (SMALL_WIDTH, height), interpolation=cv2.INTER_AREA)
        size = np.array([SMALL_WIDTH, height], np.uint16)
        (out / f"frame_{name}.bin").write_bytes(size.tobytes() + rgb565(frame).tobytes())
        faults, image, boxes, scores = reference(frame, float(limits["chips"].min()), 32)
        faults = [f for f in faults if f.score >= np.float32(limits["chips"][f.class_id])]
        lines += [f"{name} input {zlib.crc32(image):08x}",
                  f"{name} boxes {zlib.crc32(boxes):08x} scores {zlib.crc32(scores):08x}"]
        lines += [f"{name} fault {data.CLASSES[f.class_id]} {int(f.score * 100 + 0.5)}% at {f.left},{f.top} "
                  f"size {f.right - f.left}x{f.bottom - f.top}" for f in faults]
        lines.append(f"{name} faults {len(faults)}")
        sources.append(f"{name}: {source}")
    (out / "expected.txt").write_text("\n".join(lines) + "\n", encoding="ascii")
    print("\n".join(sources + lines))


if __name__ == "__main__":
    main()
