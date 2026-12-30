"""Accuracy: average precision per class, and how well faulty boards are told from good ones."""

import numpy as np

from data import CLASSES


def overlap(box, others):
    size = np.minimum(box[2:], others[:, 2:]) - np.maximum(box[:2], others[:, :2])
    shared = np.prod(np.maximum(size, 0), 1)
    return shared / (np.prod(box[2:] - box[:2]) + np.prod(others[:, 2:] - others[:, :2], 1) - shared + 1e-9)


def decode(boxes, scores, lowest=0.02, limit=0.45, most=128):
    """Network output to rows of class, score, left, top, right, bottom. The same steps as cfd_postprocess()."""
    kind, score = scores.argmax(0), scores.max(0)
    order = [i for i in np.argsort(-score, kind="stable")[:most] if score[i] >= lowest]
    kept = []
    for i in order:
        x, y, w, h = boxes[:, i]
        box = np.array([x - w / 2, y - h / 2, x + w / 2, y + h / 2])
        same = np.array([k[2:] for k in kept if k[0] == kind[i]]).reshape(-1, 4)
        if w > 0 and h > 0 and (not len(same) or overlap(box, same).max() <= limit):
            kept.append((kind[i], score[i], *box))
    return np.array(kept, np.float32).reshape(-1, 6)


def average_precision(found, wanted, kind, least):
    rows, total = [], 0
    for index, (own, boxes) in enumerate(zip(found, wanted)):
        rows += [(row[1], index, row[2:]) for row in own if row[0] == kind]
        total += int((boxes[:, 0] == kind).sum())
    if not total:
        return float("nan")
    used, hits = set(), []
    for _, index, box in sorted(rows, key=lambda row: -row[0]):
        real = wanted[index][wanted[index][:, 0] == kind][:, 1:]
        values = overlap(box, real) if len(real) else np.zeros(1)
        best = int(values.argmax())
        hit = values[best] >= least and (index, best) not in used
        if hit:
            used.add((index, best))
        hits.append(hit)
    if not hits:
        return 0.0
    right = np.cumsum(hits)
    precision = np.maximum.accumulate((right / np.arange(1, len(hits) + 1))[::-1])[::-1]
    return float(np.sum(precision * np.array(hits)) / total)


def board_auc(found, wanted):
    """Chance that a faulty picture gets a higher score than a good one."""
    top = np.array([own[:, 1].max() if len(own) else 0.0 for own in found])
    bad = np.array([len(boxes) > 0 for boxes in wanted])
    return float(np.mean([(top[bad] > value).mean() + 0.5 * (top[bad] == value).mean() for value in top[~bad]]))


def summary(found, wanted):
    result = {f"ap{int(100 * least)}": [average_precision(found, wanted, k, least) for k in range(len(CLASSES))]
              for least in (0.3, 0.5)}
    # A kind of fault that these pictures do not have does not count
    result["map30"], result["map50"] = np.nanmean(result["ap30"]), np.nanmean(result["ap50"])
    result["auc"] = board_auc(found, wanted)
    return result


def text(result):
    each = " ".join(f"{name} {value:.2f}" for name, value in zip(CLASSES, result["ap50"]))
    return f"mAP50 {result['map50']:.3f} ({each})  mAP30 {result['map30']:.3f}  AUC {result['auc']:.3f}"
