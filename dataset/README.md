# Dataset layout

The network in [`model/`](../model/README.md) is trained on public photographs of circuit boards and of chips with generated faults. This page says how your own dataset of chip images must look, and `tools/check_dataset.py` checks it.

```
my-dataset/
├── train/
│   ├── images/   chip01-0001.png, chip01-0002.png, ...
│   └── labels/   chip01-0001.txt, ...
├── val/          same layout
└── test/         same layout
```

- One label file per image, with the same name. A chip without a fault has an **empty** label file, so that a forgotten label is noticed.
- One fault per line: `class centre_x centre_y width height`, all from 0 to 1. This is the YOLO text format.
- The class numbers follow [`classes.txt`](classes.txt), counted from 0. The C code uses the same order.
- The part of the file name before the first `-` names the physical chip. All images of one chip belong to **one** part of the dataset. Otherwise the test images show chips that the network has already seen, and the measured accuracy is too high.

```
python3 tools/check_dataset.py my-dataset
```

The check lists every problem with its file and line. It ends with the number of images and faults per class.
