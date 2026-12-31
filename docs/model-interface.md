# What the library expects from the network

## Input

`[height][width][3]`, 8-bit signed, RGB. The frame keeps its proportions, and grey (114) fills the rest. `cfd_preprocess_rgb565()` takes the scale and zero point of the input for pixel values from 0 to 1.

## Output

| Tensor | Shape | Content |
|---|---|---|
| Boxes | `[4][cells]` | Centre x, centre y, width, height in input pixels |
| Scores | `[classes][cells]` | One probability per class, from 0 to 1 |

**Boxes and scores must be two tensors.** In one tensor with 8 bits, all values share one scale. Box values reach 320,
so one step is about 1.25. Every score from 0 to 1 then becomes 0 or 1 and the network appears to find nothing.

The network in `model/` has 1200 cells, 40 × 30 with 8 pixels each, and 4 classes. The library works with any network
of this form. For a YOLO network, cut the graph before the last concatenation and export both parts. A square input of
side `s` gives `(s/8)² + (s/16)² + (s/32)²` cells.

## A limit for each class

`class_confidence` in `cfd_limits_t` gives every class its own lowest score, and a limit above 1 switches a class off.
Each cell reports the best class among those that reach their limit. Do not take one low limit for all and sort the
result out afterwards: a class that is switched off would then hide a real fault in the same cell.

## Light

The network finds no fault in a picture that shows nothing, so a covered lens looks like a good chip.
`cfd_frame_contrast()` detects that. It does not detect light that is merely poor. 58 pictures with a generated fault,
made darker, show the effect:

| Brightness | 100 % | 50 % | 20 % | 10 % |
|---|---|---|---|---|
| Faulty chips reported | 20 | 11 | 2 | 0 |

So keep the light constant, and check the station with a known faulty chip at the start of every shift.

## Limits of the library

- 1 to 255 classes, frames and inputs up to 4096 pixels per side.
- The best 128 boxes above the confidence limit take part in the overlap check. When there are more, the weakest are dropped.
- `cfd_postprocess()` needs about 5 KB of stack. Nothing uses the heap.

## Memory on the chip

Measured with the program in `app/` on the emulated STM32H747:

| Memory | Size | Used |
|---|---|---|
| Flash, bank 1 | 1 MB | 853 KB: the network 422, two test pictures 312, program 119 |
| AXI SRAM, for the layers | 512 KB | 461 KB |
| SRAM of domain D2, for the whole run | 288 KB | 37 KB |
| DTCM | 128 KB | 3 KB of variables, the rest is for heap and stack |

The built-in planner of TensorFlow Lite Micro leaves gaps and would need more than the chip has.
`training/plan_memory.py` finds a plan without gaps and stores it in the network file.

One picture takes about 92 million multiplications. The time for it must be measured on a board, because the emulator
does not model caches and memory delays.

### Why not YOLO11

YOLO11n has about 2.6 million parameters and needs external flash and RAM. Its published 6.5 billion operations at
640 × 640 are about 0.5 billion multiplications at 256 × 256, five times as many as here. It is also under AGPL-3.0 or a
commercial licence. The parameter and operation counts are from the
[Ultralytics model page](https://docs.ultralytics.com/models/yolo11/).
