# What the library expects from the network

## Input

`[height][width][3]`, 8-bit signed, RGB. The frame keeps its proportions, and grey (114) fills the rest. This is the preparation that YOLO uses in training. `cfd_preprocess_rgb565()` takes the scale and zero point of the input for pixel values from 0 to 1.

## Output

| Tensor | Shape | Content |
|---|---|---|
| Boxes | `[4][anchors]` | Centre x, centre y, width, height in input pixels |
| Scores | `[5][anchors]` | One probability per class, from 0 to 1 |

**Boxes and scores must be two tensors.** The usual export gives one tensor `[9][anchors]`. When it is reduced to 8 bits, all values share one scale. Box values reach 320, so one step is about 1.25. Every score from 0 to 1 then becomes 0 or 1 and the network appears to find nothing. The fix is to cut the graph before the last concatenation and to export both parts.

The number of anchors for a square input of side `s` is `(s/8)² + (s/16)² + (s/32)²`. That is 1344 for 256 and 2100 for 320.

## Limits of the library

- 1 to 255 classes, frames and inputs up to 4096 pixels per side.
- The best 128 boxes above the confidence limit take part in the overlap check. When there are more, the weakest are dropped.
- `cfd_postprocess()` needs about 4 KB of stack. Nothing uses the heap.

## Does YOLO11 fit this chip?

Not shown yet. These figures say what to expect:

| Resource | STM32H747I-DISCO | YOLO11n |
|---|---|---|
| Weights | 2 MB internal flash, 128 MB external QSPI flash | About 2.6 million parameters, so about 2.6 MB in 8 bits. They must be in the external flash |
| Input image, 256 × 256 | 1 MB internal RAM, 32 MB external SDRAM | 192 KB |
| Input image, 320 × 320 | as above | 300 KB |
| Work, 256 × 256 | One Cortex-M7 at up to 480 MHz | About 0.5 billion multiplications, from the published 6.5 billion operations at 640 × 640. At one per clock cycle that is about one second, and external memory makes it slower |

The parameter and operation counts are from the [Ultralytics model page](https://docs.ultralytics.com/models/yolo11/). Real numbers must come from ST's analysis tool and from the board. If one second per chip is too slow, a smaller network or a chip with an accelerator, such as the STM32N6, is the next option.
