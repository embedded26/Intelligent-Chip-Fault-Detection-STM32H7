#!/usr/bin/env python3
"""Check a labelled dataset before training. Needs only the standard library.

Usage: check_dataset.py <dataset folder>
The layout is described in dataset/README.md.
"""

import collections
import hashlib
import math
import pathlib
import sys

PARTS = ("train", "val", "test")
IMAGES = {".png", ".jpg", ".jpeg", ".bmp"}
CLASSES = pathlib.Path(__file__).resolve().parent.parent / "dataset" / "classes.txt"


def read_classes(path=CLASSES):
    return path.read_text(encoding="utf-8").split()


def check_line(line, class_count):
    """Return (class number, problem). One of them is None."""
    fields = line.split()
    if len(fields) != 5:
        return None, f"{len(fields)} values instead of 5"
    try:
        class_id = int(fields[0])
        x, y, width, height = (float(field) for field in fields[1:])
    except ValueError:
        return None, "not a number"
    if not 0 <= class_id < class_count:
        return None, f"class {class_id} does not exist"
    if not all(math.isfinite(value) for value in (x, y, width, height)):
        return None, "not a finite number"
    if width <= 0 or height <= 0:
        return None, "box without area"
    rounding = 1e-4
    if (min(x - width / 2, y - height / 2) < -rounding
            or max(x + width / 2, y + height / 2) > 1 + rounding):
        return None, "box reaches outside the image"
    return class_id, None


def check_dataset(root, classes):
    """Return (problems, images per part, faults per part and class)."""
    problems = []
    images = collections.Counter()
    faults = collections.defaultdict(collections.Counter)
    chips = collections.defaultdict(set)
    contents = {}

    for part in PARTS:
        folder = root / part
        if not (folder / "images").is_dir():
            problems.append(f"{part}/images: folder is missing")
            continue
        names = set()
        for image in sorted((folder / "images").iterdir()):
            name = image.relative_to(root)
            if image.suffix.lower() not in IMAGES:
                problems.append(f"{name}: not an image")
                continue
            if image.stem in names:
                problems.append(f"{name}: another image has the same name")
            names.add(image.stem)
            images[part] += 1
            chips[image.stem.split("-")[0]].add(part)
            digest = hashlib.sha256(image.read_bytes()).digest()
            if digest in contents:
                problems.append(f"{name}: same content as {contents[digest]}")
            contents.setdefault(digest, name)

            label = folder / "labels" / f"{image.stem}.txt"
            if not label.is_file():
                problems.append(f"{name}: no label file")
                continue
            try:
                lines = label.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                problems.append(f"{label.relative_to(root)}: not a text file")
                continue
            for number, line in enumerate(lines, 1):
                if not line.strip():
                    continue
                class_id, problem = check_line(line, len(classes))
                if problem:
                    problems.append(f"{label.relative_to(root)}:{number}: {problem}")
                else:
                    faults[part][classes[class_id]] += 1
        for label in sorted((folder / "labels").glob("*.txt")):
            if label.stem not in names:
                problems.append(f"{label.relative_to(root)}: no image for this label")
        if not names:
            problems.append(f"{part}/images: no images")

    for chip, parts in sorted(chips.items()):
        if len(parts) > 1:
            problems.append(f"chip {chip}: images in {' and '.join(sorted(parts))}")
    for part in PARTS:
        for name in classes:
            if images[part] and not faults[part][name]:
                problems.append(f"{part}: no example of {name}")
    return problems, images, faults


def main(arguments):
    if len(arguments) != 1 or not pathlib.Path(arguments[0]).is_dir():
        print(__doc__, file=sys.stderr)
        return 2
    classes = read_classes()
    problems, images, faults = check_dataset(pathlib.Path(arguments[0]), classes)
    for problem in problems:
        print(problem)
    width = max(map(len, classes))
    print(f"{'':{width}}" + "".join(f"{part:>8}" for part in PARTS))
    print(f"{'images':{width}}" + "".join(f"{images[part]:8}" for part in PARTS))
    for name in classes:
        print(f"{name:{width}}" + "".join(f"{faults[part][name]:8}" for part in PARTS))
    print(f"{len(problems)} problems" if problems else "The dataset is complete.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
