"""Chips on real photographs and drawn chips, with generated faults.

There is no free collection of faulty chip packages. So the faults are made here: a pin is taken away or bent,
the package gets a scratch or a crack. chips.csv names 47 photographs from Open Images (Google, CC BY 2.0) and
the corners of 101 chips on them. The photographs are divided into 'train', 'val' and 'test', so no photograph is
in two parts.

Usage: chips.py <folder>      downloads the photographs
"""

import csv
import sys
import urllib.request
from pathlib import Path

import cv2
import numpy as np

import data

TABLE = Path(__file__).with_name("chips.csv")
SOURCE = "https://open-images-dataset.s3.amazonaws.com/"
MARGIN = 0.3            # around a package, as a share of its longer side
LARGEST = 900
FAINTEST = 18           # a fault changes the brightness by at least this much of 255, or nobody could see it
FINEST = 6              # pixels of the network between two pins. Closer pins cannot be judged, so they get no fault
BEND, SCRATCH, MISSING, CRACK = (data.CLASSES.index(name) for name in ("bent", "scratch", "missing", "crack"))


class Chip:
    """A package seen straight from above. 'pins' has rows of side, pitch, length and centres of the pins."""

    def __init__(self, picture, width, height, margin, pins, name):
        self.picture, self.width, self.height, self.margin = picture, width, height, margin
        self.pins, self.name = pins, name


def turned(picture, side):
    """A view of the picture in which this side of the package is at the top."""
    return np.rot90(picture, -"TLBR".index(side))


def back(box, side, shape):
    """Box in the turned picture (left, top, right, bottom) to a box in the picture."""
    left, top, right, bottom = box
    height, width = shape[:2]
    return {"T": (left, top, right, bottom), "L": (top, height - right, bottom, height - left),
            "B": (width - right, height - bottom, width - left, height - top),
            "R": (width - bottom, left, width - top, right)}[side]


def find_pins(picture, width, height, margin, side):
    """Pins are a regular pattern of light and dark next to the package. None if it is not clear."""
    view = cv2.cvtColor(np.ascontiguousarray(turned(picture, side)), cv2.COLOR_RGB2GRAY).astype(np.float32)
    length = int(width if side in "TB" else height)
    edge, first, size = int(margin), int(margin), 4096
    found = []
    for distance in range(2, int(margin * 0.6), 2):
        row = view[edge - distance - 1:edge - distance + 2, first:first + length].mean(0)
        row = row - cv2.GaussianBlur(row[None], (0, 0), length / 12)[0]
        power = np.abs(np.fft.rfft(row * np.hanning(length), size))
        power[:size * 4 // length] = 0
        power[size // 3:] = 0
        best = int(power.argmax())
        clear = power[best] / (power.std() + 1e-6) * min(row.std(), 30) / 30
        found.append((clear, size / max(best, 1), distance, row))
    clear, pitch, _, row = max(found, key=lambda item: item[0])
    if clear < 6 or pitch < 7:
        return None
    row = cv2.GaussianBlur(row[None], (0, 0), pitch / 6)[0]
    phases = np.arange(0, pitch, 0.25)
    places = [np.arange(p, length - 1, pitch) for p in phases]
    start = places[int(np.argmax([np.interp(p, np.arange(length), row).mean() for p in places]))]
    centres = []
    for place in start:
        low, high = max(int(place - pitch * 0.25), 0), min(int(place + pitch * 0.25) + 2, length)
        peak = low + int(row[low:high].argmax())
        if pitch * 0.6 < peak < length - pitch * 0.6 and row[peak] > 0.3 * row.std():
            centres.append(first + peak)
    reach = [d for c, p, d, _ in found if abs(p - pitch) < 0.06 * pitch and c > 0.4 * clear]
    return (side, pitch, max(reach) + 3, centres) if len(centres) > 4 else None


def load(folder, part):
    chips = []
    with open(TABLE, encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row["part"] == part]
    for row in rows:
        photo = cv2.imread(str(Path(folder) / Path(row["image"]).name) + ".jpg")
        corners = np.array([float(v) for v in row["corners"].split()], np.float32).reshape(4, 2)
        sides = np.linalg.norm(np.roll(corners, -1, 0) - corners, axis=1)
        width, height = (sides[0] + sides[2]) / 2, (sides[1] + sides[3]) / 2
        scale = min(1, LARGEST / max(width, height))
        width, height = width * scale, height * scale
        margin = MARGIN * max(width, height)
        flat = np.array([[0, 0], [width, 0], [width, height], [0, height]], np.float32) + np.float32(margin)
        size = int(width + 2 * margin), int(height + 2 * margin)
        picture = cv2.warpPerspective(cv2.cvtColor(photo, cv2.COLOR_BGR2RGB),
                                      cv2.getPerspectiveTransform(corners, flat), size, borderValue=(data.PAD,) * 3)
        pins = [find_pins(picture, width, height, margin, side) for side in row["sides"]]
        chips.append(Chip(picture, width, height, margin, [p for p in pins if p],
                          f"{row['image']} {row['corners']}"))
    return chips


def line(rng, start, angle, length, bend, steps=14):
    """Points of a line that changes its direction by chance."""
    points = [np.array(start, float)]
    for _ in range(steps):
        angle += rng.normal(0, bend)
        points.append(points[-1] + length / steps * np.array([np.cos(angle), np.sin(angle)]))
    return np.array(points)


def draw(shape, points, thickness):
    """Coverage from 0 to 1 of a soft line. 'thickness' has one value per point."""
    big = np.zeros(shape[:2], np.float32)
    for a, b, t in zip(points[:-1], points[1:], thickness):
        whole = max(int(np.ceil(t)), 1)
        cv2.line(big, tuple(int(v * 16) for v in a), tuple(int(v * 16) for v in b), min(t / whole, 1.0), whole,
                 cv2.LINE_AA, 4)
    return cv2.GaussianBlur(big, (0, 0), 0.6)


def extent(points, extra=2):
    low, high = points.min(0) - extra, points.max(0) + extra
    return (*low, *high)


def package_fault(picture, chip, kind, window, rng):
    """Scratch or crack inside the part of the package that the window shows."""
    left, top, right, bottom = window
    low = np.maximum([left, top], chip.margin) + 0.03 * (right - left)
    high = np.minimum([right, bottom], [chip.margin + chip.width, chip.margin + chip.height]) - 0.03 * (right - left)
    if (high - low < 0.15 * (right - left)).any():
        return None
    unit = (right - left) / data.WIDTH      # one pixel of the network
    length = rng.uniform(0.15, 0.6) * min(right - left, chip.width, chip.height * 1.5)
    if kind == SCRATCH:
        points = line(rng, rng.uniform(low, high), rng.uniform(0, 2 * np.pi), length, 0.06)
        thickness = unit * rng.uniform(1.0, 2.2) * np.sin(np.linspace(0.15, np.pi - 0.15, len(points)))
        colour = picture[int(points[0][1]), int(points[0][0])] + rng.uniform(45, 130)
        strength = rng.uniform(0.55, 1.0)
    else:
        # A crack starts at an edge of the package and runs inwards in jags
        side = rng.integers(4)
        start = rng.uniform(low, high)
        start[side % 2] = (low, high)[side // 2][side % 2]
        inward = [0, np.pi / 2, np.pi, 3 * np.pi / 2][side]
        points = line(rng, start, inward + rng.uniform(-0.5, 0.5), length, 0.55, 18)
        thickness = unit * rng.uniform(1.0, 2.4) * np.linspace(1.2, 0.5, len(points))
        colour = picture[int(start[1]), int(start[0])] * rng.uniform(0.0, 0.35)
        strength = rng.uniform(0.75, 1.0)
    points = np.clip(points, low, high)
    if np.linalg.norm(np.ptp(points, 0)) < 8 * unit:
        return None
    cover = draw(picture.shape, points, thickness)[..., None] * strength
    before = picture.mean(-1)
    if kind == CRACK:       # the broken edge reflects light on one side
        shine = draw(picture.shape, points + 1.3 * unit, thickness * 0.7)[..., None] * rng.uniform(0.1, 0.5)
        picture[:] = picture * (1 - shine) + 170 * shine
    picture[:] = picture * (1 - cover) + np.clip(colour, 0, 255) * cover
    changed = np.abs(picture.mean(-1) - before)[cover[..., 0] > 0.3 * strength]
    if changed.size == 0 or changed.mean() < FAINTEST:
        return None
    return (kind, *extent(points, unit))


def pin_fault(picture, chip, kind, window, rng):
    """Takes a pin away, or moves its end to the side."""
    choice = []
    for side, pitch, length, centres in chip.pins:
        if pitch * data.WIDTH / (window[2] - window[0]) < FINEST:
            continue
        for centre in centres:
            box = back((centre - pitch / 2, chip.margin - length, centre + pitch / 2, chip.margin), side, picture.shape)
            if (np.array(box[:2]) > window[:2]).all() and (np.array(box[2:]) < window[2:]).all():
                choice.append((side, pitch, length, centre))
    if not choice:
        return None
    side, pitch, length, centre = choice[rng.integers(len(choice))]
    view = turned(picture, side)
    top, bottom = int(chip.margin - length), int(chip.margin) + 1
    half = pitch / 2
    first, last = round(centre - half), round(centre + half)
    area = view[top:bottom, first:last + 1].copy()
    # What is between the pins continues where the pin was
    left_gap = view[top:bottom, first - 1:first + 2].mean(1, keepdims=True)
    right_gap = view[top:bottom, last - 1:last + 2].mean(1, keepdims=True)
    mix = np.linspace(0, 1, last - first + 1)[None, :, None]
    ground = left_gap * (1 - mix) + right_gap * mix
    if np.percentile(np.abs(area - ground).mean(-1), 75) < FAINTEST:
        return None
    ground += rng.normal(0, 2.5, ground.shape[:2])[..., None]
    view[top:bottom, first:last + 1] = np.clip(ground, 0, 255)
    if kind == MISSING:
        return (kind, *back((first, top, last + 1, bottom), side, picture.shape))
    # The pin leans over, more at its end than at the package
    shift = rng.choice((-1, 1)) * rng.uniform(0.45, 1.0) * pitch
    rows = area.shape[0]
    lean = shift * ((rows - 1 - np.arange(rows)) / max(rows - 1, 1)) ** rng.uniform(0.7, 1.6)
    grey = np.abs(area - ground).max(-1)
    inside = np.exp(-((np.arange(last - first + 1) - (centre - first)) / (0.36 * pitch)) ** 4)
    cover = np.clip(grey / (np.percentile(grey, 90) + 1e-6) * 1.4, 0, 1) * inside
    for y in range(rows):
        x = np.arange(last - first + 1) + first + lean[y]
        whole = np.arange(int(np.floor(x[0])), int(np.ceil(x[-1])) + 1)
        whole = whole[(whole >= 0) & (whole < view.shape[1])]
        alpha = np.interp(whole, x, cover[y], 0, 0)[:, None]
        moved = np.stack([np.interp(whole, x, area[y, :, c]) for c in range(3)], -1)
        view[top + y, whole] = view[top + y, whole] * (1 - alpha) + moved * alpha
    ends = np.array([first, last + 1, first + shift, last + 1 + shift])
    return (kind, *back((ends.min() + 0.15 * pitch, top, ends.max() - 0.15 * pitch, bottom), side, picture.shape))


def random_window(chip, rng):
    """The part of the picture that the camera sees, with the shape of a frame."""
    height, width = chip.picture.shape[:2]
    shape = data.HEIGHT / data.WIDTH
    full = min(max(chip.width, chip.height / shape) * 1.3, 1.6 * width)
    if chip.pins and rng.random() < 0.65:
        # Close enough to see single pins
        side, pitch, length, centres = chip.pins[rng.integers(len(chip.pins))]
        size = np.clip(data.WIDTH * pitch / rng.uniform(8, 16), 100, full)
        place = centres[rng.integers(len(centres))]
        box = back((place, chip.margin - length / 2, place, chip.margin - length / 2), side, chip.picture.shape)
        middle = np.array(box[:2]) + rng.uniform(-0.3, 0.3, 2) * (size, size * shape)
    else:
        size = full * rng.uniform(0.5, 1.0)
        middle = chip.margin + rng.uniform(0.3, 0.7, 2) * (chip.width, chip.height)
    half = np.array([size, size * shape]) / 2
    for axis, limit in enumerate((width, height)):
        middle[axis] = limit / 2 if 2 * half[axis] > limit else np.clip(middle[axis], half[axis], limit - half[axis])
    return (*(middle - half), *(middle + half))


def frame_of(chip, window, rng, kinds):
    """A camera frame of the window, with one fault of each kind that fits. Returns the frame and the boxes."""
    picture = chip.picture.astype(np.float32)
    faults = []
    for kind in kinds:
        make = pin_fault if kind in (BEND, MISSING) else package_fault
        changed = picture.copy()
        fault = make(changed, chip, kind, window, rng)
        if fault:
            faults.append(fault)
            picture = changed
    scale = data.FRAME_WIDTH / (window[2] - window[0])
    size = (data.FRAME_WIDTH, data.FRAME_WIDTH * data.HEIGHT // data.WIDTH)
    matrix = np.array([[scale, 0, -window[0] * scale], [0, scale, -window[1] * scale]])
    if scale < 0.6:
        picture = cv2.GaussianBlur(picture, (0, 0), 0.4 / scale)
    frame = cv2.warpAffine(np.clip(picture, 0, 255).astype(np.uint8), matrix, size, flags=cv2.INTER_LINEAR,
                           borderValue=(data.PAD,) * 3)
    boxes = [(k, *((np.array(b).reshape(2, 2) - window[:2]) * scale).ravel()) for k, *b in faults]
    return frame, np.array(boxes, np.float32).reshape(-1, 5)


def printed(picture, left, top, width, height, count, rng):
    """Lines of text on the package."""
    ink = rng.uniform(100, 235)
    for index in range(count):
        text = "".join(rng.choice(list("ABCDEFGHKLMNPRSTVXZ0123456789-"), rng.integers(4, 12)))
        layer = np.zeros(picture.shape[:2], np.uint8)
        place = left + int(rng.uniform(0.05, 0.4) * width), top + int((0.25 + 0.18 * index) * height)
        cv2.putText(layer, text, place, int(rng.integers(0, 5)), rng.uniform(0.5, 1.5) * max(width, height) / 400, 255,
                    int(rng.integers(1, 4)), cv2.LINE_AA)
        layer[:, left + int(width) - 4:] = 0
        layer = layer[..., None] / 255 * rng.uniform(0.3, 1.0)
        picture = picture * (1 - layer) + ink * layer
    return picture


def varied(chip, rng):
    """The same chip with another print and colour, so that the network does not learn the few chips by heart."""
    picture = chip.picture.astype(np.float32)
    left, top = int(chip.margin), int(chip.margin)
    inside = (slice(top, top + int(chip.height)), slice(left, left + int(chip.width)))
    package = picture[inside]
    if rng.random() < 0.5:      # wipe the print away: what is much lighter than the package becomes the package
        base = np.median(package, (0, 1))
        light = np.clip((package.mean(-1) - base.mean()) / 25 - 0.4, 0, 1)[..., None]
        package = package * (1 - light) + (base + rng.normal(0, 4, package.shape[:2])[..., None]) * light
    grain = cv2.GaussianBlur(rng.standard_normal(package.shape[:2], np.float32), (0, 0), rng.uniform(0.5, 1.5))
    picture[inside] = package * rng.uniform(0.6, 1.6) * rng.uniform(0.9, 1.1, 3) + grain[..., None] * rng.uniform(0, 10)
    picture = printed(picture, left, top, chip.width, chip.height, rng.integers(0, 4), rng)
    if rng.random() < 0.5:      # another colour of the board, the package and the pins stay grey
        grey = picture.mean(-1, keepdims=True)
        picture = grey + (picture - grey)[..., rng.permutation(3)] * rng.uniform(0.3, 1.3)
    return Chip(np.clip(picture, 0, 255).astype(np.uint8), chip.width, chip.height, chip.margin, chip.pins, chip.name)


def drawn(rng):
    """A chip on a board that never existed: more shapes and colours than the photographs have."""
    body = rng.uniform(260, 520)
    width, height = (body, body * rng.uniform(0.4, 1.0))
    if rng.random() < 0.5:
        width, height = height, width
    margin = MARGIN * max(width, height)
    shape = (int(height + 2 * margin), int(width + 2 * margin), 3)
    board = np.array([(20, 90, 50), (20, 50, 110), (110, 20, 25), (30, 30, 32), (180, 150, 60)][rng.integers(5)], float)
    picture = np.full(shape, board * rng.uniform(0.6, 1.4), np.float32)
    track = np.clip(board * rng.uniform(1.2, 1.7) + rng.uniform(0, 25), 0, 255)
    for _ in range(rng.integers(5, 30)):
        points = line(rng, rng.uniform((0, 0), shape[1::-1]), rng.integers(8) * np.pi / 4, 300, 0.0, 2)
        cv2.polylines(picture, [points.astype(np.int32)], False, track.tolist(), int(rng.integers(1, 6)), cv2.LINE_AA)
    pins, metal = [], rng.uniform(130, 240) * np.array([1, rng.uniform(0.9, 1), rng.uniform(0.75, 1)])
    if rng.random() < 0.85:
        pitch, length = rng.uniform(9, 42), rng.uniform(0.25, 0.7) * margin
        wide = rng.uniform(0.35, 0.6) * pitch
        for side in ("LTRB", "LR", "TB")[rng.integers(3)]:
            view = turned(picture, side)
            along = width if side in "TB" else height
            count = int(along * rng.uniform(0.8, 0.95) / pitch)
            centres = margin + along / 2 + (np.arange(count) - (count - 1) / 2) * pitch
            light = 0.55 + 0.6 * np.exp(-((np.linspace(0, 1, int(length)) - rng.uniform(0.2, 0.8)) / 0.25) ** 2)
            for centre in centres:
                x, y = int(centre - wide / 2), int(margin - length)
                if rng.random() < 0.9:
                    view[max(y - 4, 0):y + int(length * 0.35), x - 1:x + int(wide) + 2] = metal * rng.uniform(0.7, 0.9)
                view[y:y + int(length), x:x + max(int(wide), 2)] = np.minimum(
                    light[:, None, None] * metal * rng.uniform(0.85, 1.1), 255)
            pins.append((side, pitch, length, [int(c) for c in centres]))
    left, top = int(margin), int(margin)
    grain = cv2.GaussianBlur(rng.standard_normal(shape[:2], np.float32), (0, 0), rng.uniform(0.5, 1.6))
    package = rng.uniform(25, 95) * np.array([1, 1, rng.uniform(0.9, 1.1)]) + grain[..., None] * rng.uniform(3, 25)
    slope = np.linspace(rng.uniform(0.75, 1), rng.uniform(1, 1.25), shape[1])[None, :, None]
    inside = (slice(top, top + int(height)), slice(left, left + int(width)))
    picture[inside] = (package * slope)[inside]
    picture = printed(picture, left, top, width, height, rng.integers(1, 5), rng)
    if rng.random() < 0.8:
        cv2.circle(picture, (left + int(0.09 * width) + 6, top + int(0.09 * height) + 6), int(rng.integers(4, 16)),
                   (rng.uniform(10, 120),) * 3, -1, cv2.LINE_AA)
    picture = cv2.GaussianBlur(picture + 3 * rng.standard_normal(shape, np.float32), (0, 0), rng.uniform(0.6, 1.6))
    return Chip(np.clip(picture, 0, 255).astype(np.uint8), width, height, margin, pins, "drawn")


def sample(chips, rng, faulty):
    """One training picture. Four of ten chips are drawn."""
    chip = drawn(rng) if rng.random() < 0.4 else chips[rng.integers(len(chips))]
    if chip.name != "drawn" and rng.random() < 0.8:
        chip = varied(chip, rng)
    while True:
        kinds = [rng.choice((BEND, MISSING) if chip.pins and rng.random() < 0.6 else (SCRATCH, CRACK))]
        if rng.random() < 0.3:
            kinds.append(rng.choice((SCRATCH, CRACK)))
        frame, boxes = frame_of(chip, random_window(chip, rng), rng, kinds if faulty else ())
        if len(boxes) or not faulty:
            return frame, boxes


def fixed(chips, each=8):
    """The same pictures every time: each chip 'each' times without a fault and 'each' times with one."""
    result = []
    for number, chip in enumerate(chips):
        for index in range(2 * each):
            rng = np.random.default_rng((95, number, index))
            for attempt in range(40):
                kinds = [(BEND, SCRATCH, MISSING, CRACK)[(index // 2 + attempt) % 4]] if index % 2 else ()
                frame, boxes = frame_of(chip, random_window(chip, rng), rng, kinds)
                if len(boxes) == len(kinds):
                    result.append((f"{chip.name} {index}", frame, boxes))
                    break
    return result


def main():
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True, exist_ok=True)
    with open(TABLE, encoding="utf-8") as file:
        images = {row["image"] for row in csv.DictReader(file)}
    for image in sorted(images):
        target = folder / (Path(image).name + ".jpg")
        if not target.exists():
            urllib.request.urlretrieve(f"{SOURCE}{image}.jpg", target)
    print(f"{len(images)} photographs in {folder}")


if __name__ == "__main__":
    main()
