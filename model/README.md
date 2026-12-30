# The trained network

Finds missing pins and parts, bent pins, scratches, cracks and molten spots. It is trained on public photographs of
circuit boards with **real** faults and of chips with **generated** faults, because there is no free collection of
faulty chip packages. It shows that the complete path works. **It is not proven on real faulty chips, and it is not an
inspection device.**

| | |
|---|---|
| Structure | MobileNet v1 with a quarter of the channels, then two heads on a grid of 40 × 30 cells |
| Input | 320 × 240, 8 bits |
| Size | 422,112 bytes of flash, 498 KB of RAM. Both fit inside the STM32H747 |
| Start | Weights of Keras Applications, trained on ImageNet |
| Boards | VisA, `pcb1`, `pcb2` and `pcb3`, real faults, with the split of its authors |
| Chips | 101 chips on 47 photographs from Open Images, and drawn chips in the training. All faults are generated |

## Measured accuracy

Measured on the parts `test`, which were not used for training. The figures are for the complete
path: camera format, C library, 8-bit network.

**Chips, generated faults.** 13 photographs with 29 chips that the training never saw, 1392 pictures of them:

| | Result |
|---|---|
| Pictures with a fault that it reports | **328 of 696** (47 %) |
| Chips with a missing pin that it reports | 29 of 68 |
| Chips with a bent pin that it reports | 30 of 82 |
| Chips with a scratch that it reports | 135 of 291 |
| Chips with a crack that it reports | 134 of 255 |
| Pictures without a fault that it reports by mistake | **88 of 696** (13 %) |
| Order of good and faulty pictures (AUC) | 0.776 |
| Position of the faults (mAP50) | 0.213 |

**Circuit boards, real faults:**

| | Result |
|---|---|
| Faulty boards that it reports | **87 of 120** (72 %) |
| Good boards that it reports by mistake | **77 of 1,204** (6 %) |
| Order of good and faulty boards (AUC) | 0.911 |
| Position of the faults (mAP50) | 0.195 |

Each kind of fault has its own lowest score, for chips and for boards ([`network.h`](network.h)). They were set on the
parts `val`, so that about 5 % of their good pictures are reported. On `test` it is more. Melted spots on chips and
cracks on boards are never reported, because there is no example to measure them with.

Earlier versions were measured on `test` too. They showed that the training needed more chips, stronger changes of the
pictures and faults that can be seen, so these figures are a little better than on completely new pictures. The network
was chosen on `val`. A network for the boards alone was better at boards: it reported 92 of 120 faulty and 61 of 1,204
good ones.

**What to know before using it**

- A generated fault is not a real one. Real cracks and bent pins can look different, so expect lower figures on them.
- A missing or bent pin can only be seen if the pins are at least 6 pixels apart in the picture of the network. So a chip
  with fine pins needs several close pictures. The faults on pins were generated only where this holds.
- The 29 chips give several pictures each, so the figures for chips are rough.
- The chips are photographed on boards, by many people with many cameras, not in one inspection station.
- VisA does not say which pictures show the same board, so a board of the test part may also be in the training part.
- Another camera, light or distance needs new training. `python3 tools/check_dataset.py` checks your own pictures.

## How the faults are made

[`training/chips.py`](../training/chips.py) turns each chip so that the camera looks straight down on it, and finds
its pins by their regular pattern. Then it changes the photograph. A fault that changes the brightness too little to
be seen is not used:

| Fault | Change |
|---|---|
| Missing pin | The pin is replaced with what is between it and its neighbours |
| Bent pin | The pixels of the pin lean to the side, most at its end |
| Scratch | A thin, light line with pointed ends on the package |
| Crack | A jagged, dark line from the edge of the package, with a bright broken edge |

## Files

| File | Content |
|---|---|
| `faults.tflite` | The network in 8 bits, with a plan for its memory |
| `network.h` | Fault names, lowest scores, size and checksum of the file |
| `accuracy.json` | All measured figures |
| `frame_faulty.bin`, `frame_good.bin` | Two chips of the test part as RGB565, for the emulated chip |
| `expected.txt` | What the program must print for them, computed on a PC |

## Train it again

VisA is 1.8 GB, the photographs of chips are 16 MB. The training takes about an hour on a PC without a graphics card.

```
pip install -r training/requirements.txt
make build/libcfd.so
python3 training/chips.py PHOTO_FOLDER                       # downloads the photographs
python3 training/train.py VISA_FOLDER PHOTO_FOLDER run       # keeps the best network on 'val'
python3 training/export.py run/best.keras VISA_FOLDER PHOTO_FOLDER model
```

This network is from round 70 of 100. The random numbers have a fixed start, but another processor or library version
gives a slightly different network.

## Source of the data

The network is derived from both sources below. The pictures were changed as described above.

**VisA**, © Amazon.com, Inc. or its affiliates, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/):

> Y. Zou, J. Jeong, L. Pemula, D. Zhang, O. Dabeer: *SPot-the-Difference Self-Supervised Pre-training for Anomaly
> Detection and Segmentation*, ECCV 2022. Data: <https://github.com/amazon-science/spot-diff>

**Photographs of chips** from [Open Images](https://storage.googleapis.com/openimages/web/index.html), each
[CC BY 2.0](https://creativecommons.org/licenses/by/2.0/). [`training/chips.csv`](../training/chips.csv) names the author,
title and page of all 47. The two frames in this folder were cut out, turned, made smaller and converted to RGB565, and
the faulty one has a generated fault:

- `frame_faulty.bin`: "Elektron Analog Four" by Pete Brown, <https://www.flickr.com/photos/psychlist1972/8419386362>
- `frame_good.bin`: "20090117-trident-tvga-9000a-large" by Rene Schwietzke, <https://www.flickr.com/photos/rene-germany/6268358158>
