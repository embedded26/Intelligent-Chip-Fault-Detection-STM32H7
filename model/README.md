# The trained network

Finds bent pins, molten spots, scratches and missing parts on **photographs of circuit boards**. It is trained on
public data, because there are no labelled pictures of chips yet. It shows that the complete path works. It is not an
inspection device.

| | |
|---|---|
| Structure | MobileNet v1 with a quarter of the channels, then two heads on a grid of 40 × 30 cells |
| Input | 320 × 240, 8 bits |
| Size | 421,912 bytes of flash, 498 KB of RAM. Both fit inside the STM32H747 |
| Start | Weights of Keras Applications, trained on ImageNet |
| Data | VisA, boards `pcb1`, `pcb2` and `pcb3`, with the split of its authors |

## Measured accuracy

Measured on the part `test`, which was not used for training or for any choice. The figures are for the complete path:
camera format, C library, 8-bit network.

| | Result |
|---|---|
| Faulty boards that it reports | **92 of 120** (77 %) |
| Good boards that it reports by mistake | **61 of 1,204** (5 %) |
| Order of good and faulty boards (AUC) | 0.925 |
| Position of the faults (mAP50) | 0.205: bent 0.39, missing 0.17, melt 0.13, scratch 0.13 |

So it tells good boards from faulty ones fairly well, and it is weak at showing the exact place and at naming scratches
and molten spots. The confidence limit was set on the part `val`, so that 5 % of its good boards are reported.

An earlier, shorter training reported 97 of 120 faulty and 54 of 1,204 good boards. The one here was chosen because it
was better on `val`. The test results of both are within what 120 faulty boards can tell apart.

**What to know before using it**

- The pictures show whole boards with pin headers and parts, not single chip packages.
- VisA does not say which pictures show the same board, so a board of the test part may also be in the training part.
- Good and faulty boards may have been photographed differently, which would make them easier to tell apart.
- Another camera, light or distance needs new training. `python3 tools/check_dataset.py` checks your own pictures.

## Files

| File | Content |
|---|---|
| `visa_pcb.tflite` | The network in 8 bits, with a plan for its memory |
| `network.h` | Fault names, confidence limit, size and checksum of the file |
| `accuracy.json` | All measured figures |
| `frame_faulty.bin`, `frame_good.bin` | Two boards of the test part as RGB565, for the emulated chip |
| `expected.txt` | What the program must print for them, computed on a PC |

## Train it again

VisA is 1.8 GB. The training takes hours on a PC without a graphics card.

```
pip install -r training/requirements.txt
make build/libcfd.so
python3 training/train.py VISA_FOLDER run 200        # keeps the best network on 'val'
python3 training/export.py run/best.keras VISA_FOLDER model
```

This network is from round 60. The training was planned for 200 rounds and stopped after 150, because it had not
improved since. The random numbers have a fixed start, but another processor or library version gives a slightly
different network.

## Source of the data

The network and the two pictures are derived from **VisA**, © Amazon.com, Inc. or its affiliates, licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The pictures were made smaller and converted to RGB565.

> Y. Zou, J. Jeong, L. Pemula, D. Zhang, O. Dabeer: *SPot-the-Difference Self-Supervised Pre-training for Anomaly
> Detection and Segmentation*, ECCV 2022. Data: <https://github.com/amazon-science/spot-diff>
