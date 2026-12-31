#!/usr/bin/env python3
"""Compare the C library with an independent version of the same steps in Python.

Random frames, sizes, quantisations and network outputs go through both.
Usage: test_reference.py <libcfd.so> [rounds]
"""

import ctypes
import math
import random
import struct
import sys
from fractions import Fraction

CLASSES = 5
MAX_CANDIDATES = 128


class Letterbox(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint16) for name in (
        "frame_width", "frame_height", "input_width", "input_height",
        "scaled_width", "scaled_height", "pad_left", "pad_top")]


class Quant(ctypes.Structure):
    _fields_ = [("scale", ctypes.c_float), ("zero_point", ctypes.c_int32)]


class Output(ctypes.Structure):
    _fields_ = [("boxes", ctypes.c_char_p), ("scores", ctypes.c_char_p),
                ("anchors", ctypes.c_uint32), ("classes", ctypes.c_uint32),
                ("box_quant", Quant), ("score_quant", Quant)]


class Limits(ctypes.Structure):
    _fields_ = [("confidence", ctypes.c_float), ("overlap", ctypes.c_float),
                ("class_confidence", ctypes.POINTER(ctypes.c_float))]


class Fault(ctypes.Structure):
    _fields_ = [(name, ctypes.c_int16) for name in ("left", "top", "right", "bottom")]
    _fields_ += [("score", ctypes.c_float), ("class_id", ctypes.c_uint8)]


def half_up(value):
    return math.floor(value + Fraction(1, 2))


def letterbox(frame, side):
    scale = min(Fraction(side[0], frame[0]), Fraction(side[1], frame[1]))
    scaled = [max(1, half_up(length * scale)) for length in frame]
    return scaled, [(side[i] - scaled[i]) // 2 for i in (0, 1)]


def expand(pixel):
    red, green, blue = pixel >> 11, (pixel >> 5) & 63, pixel & 31
    return red << 3 | red >> 2, green << 2 | green >> 4, blue << 3 | blue >> 2


def picture_value(frame, stride, size, scaled, column, row):
    """Exact bilinear value of one output pixel."""
    at = []
    for axis, position in enumerate((column, row)):
        value = (position + Fraction(1, 2)) * size[axis] / scaled[axis] - Fraction(1, 2)
        value = min(max(value, 0), size[axis] - 1)
        first = math.floor(value)
        at.append((first, min(first + 1, size[axis] - 1), value - first))
    (x0, x1, fx), (y0, y1, fy) = at
    corners = [expand(frame[y * stride + x]) for y in (y0, y1) for x in (x0, x1)]
    return [(corners[0][c] * (1 - fx) + corners[1][c] * fx) * (1 - fy)
            + (corners[2][c] * (1 - fx) + corners[3][c] * fx) * fy for c in range(3)]


def check_preprocess(library, rng):
    size = [rng.randint(1, 60), rng.randint(1, 60)]
    side = [rng.randint(8, 48), rng.randint(8, 48)]
    stride = size[0] + rng.randint(0, 5)
    frame = [rng.randrange(65536) for _ in range(stride * size[1])]
    box = Letterbox()
    assert library.cfd_letterbox_init(ctypes.byref(box), *size, *side) == 0
    scaled, pad = letterbox(size, side)
    assert [box.scaled_width, box.scaled_height] == scaled, (size, side)
    assert [box.pad_left, box.pad_top] == pad, (size, side)

    data = (ctypes.c_uint16 * len(frame))(*frame)
    result = (ctypes.c_int8 * (side[0] * side[1] * 3))()
    quant = Quant(1 / 255, -128)
    assert library.cfd_preprocess_rgb565(
        data, stride, ctypes.byref(box), quant, result, len(result)) == 0
    for y in range(side[1]):
        for x in range(side[0]):
            column, row = x - pad[0], y - pad[1]
            inside = 0 <= column < scaled[0] and 0 <= row < scaled[1]
            wanted = (picture_value(frame, stride, size, scaled, column, row)
                      if inside else (114, 114, 114))
            for c in range(3):
                found = result[(y * side[0] + x) * 3 + c] + 128
                # The library rounds its weights to 1/256.
                assert abs(found - wanted[c]) <= (2 if inside else 0), (x, y, c, found, wanted[c])


def single(value):
    return struct.unpack("f", struct.pack("f", value))[0]


def reference_faults(boxes, scores, anchors, box_quant, score_quant, size, side, limits):
    scaled, pad = letterbox(size, side)
    found = []
    for anchor in range(anchors):
        column = [scores[c * anchors + anchor] for c in range(CLASSES)]
        reached = [c for c in range(CLASSES) if (column[c] - score_quant[1]) * score_quant[0] >= limits[0][c]]
        if not reached:
            continue
        best = max(reached, key=lambda c: (column[c], -c))
        score = (column[best] - score_quant[1]) * score_quant[0]
        x, y, w, h = ((boxes[p * anchors + anchor] - box_quant[1]) * box_quant[0] for p in range(4))
        if w > 0 and h > 0:
            found.append((-score, anchor, best, (x - w / 2, y - h / 2, x + w / 2, y + h / 2)))
    found.sort()
    kept = []
    for item in found[:MAX_CANDIDATES]:
        if all(other[2] != item[2] or overlap(other[3], item[3]) <= limits[1] for other in kept):
            kept.append(item)
    faults = []
    for score, _, class_id, corners in kept:
        frame = []
        for i, value in enumerate(corners):
            axis = i % 2
            value = (value - pad[axis]) * size[axis] / scaled[axis]
            frame.append(min(max(value, 0), size[axis]))
        faults.append((class_id, -score, frame))
    return faults


def overlap(a, b):
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0
    shared = width * height
    return shared / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - shared)


def check_postprocess(library, rng):
    anchors = rng.randint(1, 300)
    size = [rng.randint(16, 1000), rng.randint(16, 1000)]
    side = [rng.choice((32, 64, 128, 320))] * 2
    boxes = [rng.randint(-128, 127) for _ in range(4 * anchors)]
    scores = [rng.randint(-128, rng.choice((0, 127))) for _ in range(CLASSES * anchors)]
    # Powers of two, so that both sides calculate without rounding.
    box_quant = (side[0] / 256 if side[0] != 320 else 1.25, rng.choice((-128, -100, 0)))
    score_quant = (1 / 256, -128)
    same = rng.random() < 0.5       # one limit for all classes, or one for each. No score reaches 2
    lowest = [rng.choice((0.25, 0.5, 0.75))] * CLASSES if same else [rng.choice((0.25, 0.5, 0.75, 2.0)) for _ in range(CLASSES)]
    limits = (lowest, 0.4501)
    given = Limits(lowest[0], limits[1], None) if same else Limits(0, limits[1], (ctypes.c_float * CLASSES)(*lowest))

    box = Letterbox()
    assert library.cfd_letterbox_init(ctypes.byref(box), *size, *side) == 0
    output = Output(bytes(v & 255 for v in boxes), bytes(v & 255 for v in scores),
                    anchors, CLASSES, Quant(*box_quant), Quant(*score_quant))
    faults = (Fault * MAX_CANDIDATES)()
    count = library.cfd_postprocess(ctypes.byref(output), ctypes.byref(box), given,
                                    faults, MAX_CANDIDATES)
    assert count >= 0

    wanted = reference_faults(boxes, scores, anchors, box_quant, score_quant, size, side, limits)
    position = 0
    for class_id, score, corners in wanted:
        rounded = [math.floor(v + 0.5) for v in corners]
        if position < count:
            fault = faults[position]
            values = (fault.left, fault.top, fault.right, fault.bottom)
            if (fault.class_id == class_id and fault.score == single(score)
                    and all(abs(a - b) <= 1 for a, b in zip(values, rounded))):
                position += 1
                continue
        # Only a box without a full pixel inside the frame may be left out.
        assert corners[2] - corners[0] < 1.01 or corners[3] - corners[1] < 1.01, (class_id, corners)
    assert position == count, (position, count, len(wanted))
    return count


def main():
    library = ctypes.CDLL(sys.argv[1])
    library.cfd_preprocess_rgb565.argtypes = [
        ctypes.POINTER(ctypes.c_uint16), ctypes.c_size_t, ctypes.POINTER(Letterbox), Quant,
        ctypes.POINTER(ctypes.c_int8), ctypes.c_size_t]
    library.cfd_postprocess.argtypes = [
        ctypes.POINTER(Output), ctypes.POINTER(Letterbox), Limits, ctypes.POINTER(Fault),
        ctypes.c_uint32]
    library.cfd_postprocess.restype = ctypes.c_int32
    rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    rng = random.Random(20261229)
    for _ in range(rounds // 10):
        check_preprocess(library, rng)
    faults = sum(check_postprocess(library, rng) for _ in range(rounds))
    print(f"PASS: {rounds // 10} pictures and {rounds} network outputs, {faults} faults agree")


if __name__ == "__main__":
    main()
