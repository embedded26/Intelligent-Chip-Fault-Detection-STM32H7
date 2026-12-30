"""Pictures and faults of the VisA dataset, and the random changes for training.

VisA (Amazon, CC BY 4.0) has photographs of circuit boards with bent pins, molten spots, scratches and
missing parts. A mask marks every fault. The parts 'train' and 'test' are the ones its authors published
(2cls_highshot). A fifth of 'train' is set aside as 'val', for every decision made during training.
"""

import csv
import zlib
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

BOARDS = ("pcb1", "pcb2", "pcb3")
CLASSES = ("bent", "melt", "scratch", "missing", "crack")     # VisA has the first four, as mask values 1 to 4
FRAME_WIDTH = 640
WIDTH, HEIGHT = 320, 240
PAD = 114


def boxes_of(mask, scale):
    """Rows of class, left, top, right, bottom in frame pixels. Parts of a fault that nearly touch are one."""
    rows = []
    for value in range(1, len(CLASSES) + 1):
        area = mask == value
        if not area.any():
            continue
        labels, _ = ndimage.label(ndimage.binary_dilation(area, iterations=12))
        for index in range(1, labels.max() + 1):
            y, x = np.nonzero(area & (labels == index))
            if len(x) >= 20:
                rows.append((value - 1, x.min() * scale, y.min() * scale, (x.max() + 1) * scale,
                             (y.max() + 1) * scale))
    return np.array(rows, np.float32).reshape(-1, 5)


def load(root, part):
    """All pictures of a part as (name, frame, boxes). Frames are 640 pixels wide, as from a camera."""
    root = Path(root)
    result = []
    with open(root / "split_csv" / "2cls_highshot.csv", encoding="ascii") as file:
        rows = [row for row in csv.DictReader(file) if row["object"] in BOARDS]
    for row in rows:
        name = row["image"]
        own = row["split"]
        if own == "train" and zlib.crc32(name.encode()) % 5 == 0:
            own = "val"
        if own != part:
            continue
        image = cv2.cvtColor(cv2.imread(str(root / name)), cv2.COLOR_BGR2RGB)
        scale = FRAME_WIDTH / image.shape[1]
        frame = cv2.resize(image, (FRAME_WIDTH, round(image.shape[0] * scale)), interpolation=cv2.INTER_AREA)
        mask = cv2.imread(str(root / row["mask"]), cv2.IMREAD_UNCHANGED) if row["mask"] else None
        boxes = boxes_of(mask, scale) if mask is not None else np.zeros((0, 5), np.float32)
        result.append((name, frame, boxes))
    return result


def network_input(frame, boxes, change=None):
    """Fits a frame into the input as cfd_preprocess_rgb565() does. 'change' is an extra 3x3 matrix."""
    height, width = frame.shape[:2]
    scale = min(WIDTH / width, HEIGHT / height)
    pad_x, pad_y = (WIDTH - round(width * scale)) // 2, (HEIGHT - round(height * scale)) // 2
    matrix = np.array([[scale, 0, pad_x + scale / 2 - 0.5], [0, scale, pad_y + scale / 2 - 0.5], [0, 0, 1]])
    if change is not None:
        matrix = change @ matrix
        # Halve first, so that the reduction does not skip pixels
    image = cv2.warpAffine(cv2.blur(frame, (2, 2)) if scale <= 0.5 else frame, matrix[:2], (WIDTH, HEIGHT),
                           flags=cv2.INTER_LINEAR, borderValue=(PAD, PAD, PAD))
    moved = []
    for kind, left, top, right, bottom in boxes:
        corners = matrix @ np.array([[left, right, left, right], [top, top, bottom, bottom], [1, 1, 1, 1]])
        a, b = np.maximum(corners[:2].min(1), 0), np.minimum(corners[:2].max(1), (WIDTH, HEIGHT))
        if (b - a > 2).all():
            moved.append((kind, *a, *b))
    return image, np.array(moved, np.float32).reshape(-1, 5)


def random_change(rng):
    angle, size = np.radians(rng.uniform(-12, 12)), rng.uniform(0.85, 1.3)
    cos, sin = size * np.cos(angle), size * np.sin(angle)
    turn = np.array([[cos, -sin, 0], [sin, cos, 0], [0, 0, 1]])
    flip = np.diag([rng.choice((-1, 1)), rng.choice((-1, 1)), 1])
    to_centre = np.array([[1, 0, -WIDTH / 2], [0, 1, -HEIGHT / 2], [0, 0, 1]])
    back = np.array([[1, 0, WIDTH / 2 + rng.uniform(-30, 30)], [0, 1, HEIGHT / 2 + rng.uniform(-22, 22)], [0, 0, 1]])
    return back @ turn @ flip @ to_centre


def random_colour(image, rng):
    image = image.astype(np.float32) * rng.uniform(0.75, 1.25) * rng.uniform(0.92, 1.08, 3)
    mean = image.mean()
    image = (image - mean) * rng.uniform(0.75, 1.25) + mean + rng.normal(0, rng.uniform(0, 5), image.shape)
    return np.clip(image, 0, 255)
