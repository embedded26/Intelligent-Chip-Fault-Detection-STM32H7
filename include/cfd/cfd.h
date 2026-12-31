/* SPDX-License-Identifier: MIT */
/*
 * Chip fault detection: the steps before and after the neural network.
 *
 *   camera frame -> cfd_preprocess_rgb565() -> int8 image -> [network] ->
 *   int8 boxes and scores -> cfd_postprocess() -> faults in camera pixels
 *
 * No heap, no global state, no operating system. All sizes are checked, and
 * every function can be called with any tensor content.
 */

#ifndef CFD_CFD_H
#define CFD_CFD_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Boxes kept before overlapping ones are removed. */
#define CFD_MAX_CANDIDATES 128u

typedef enum {
	CFD_OK = 0,
	CFD_ERR_ARGUMENT = -1, /* null pointer, zero size or value out of range */
	CFD_ERR_SIZE = -2,     /* a buffer is too small */
} cfd_status_t;

/* Fault classes, in the order of dataset/classes.txt. */
typedef enum {
	CFD_MISSING_PIN = 0,
	CFD_BENT_PIN,
	CFD_SCRATCH,
	CFD_CRACK,
	CFD_MISALIGNMENT,
	CFD_CLASS_COUNT
} cfd_class_t;

/* real = scale * (stored - zero_point) */
typedef struct {
	float scale;
	int32_t zero_point;
} cfd_quant_t;

/* How a camera frame sits inside the square input of the network. */
typedef struct {
	uint16_t frame_width, frame_height;
	uint16_t input_width, input_height;
	uint16_t scaled_width, scaled_height;
	uint16_t pad_left, pad_top;
} cfd_letterbox_t;

/*
 * Network output, already split into boxes and scores.
 *
 * Boxes and scores need their own quantisation. One shared scale covers box
 * values up to the input size, so every score between 0 and 1 would round to
 * the same number. docs/model-interface.md shows how to split the output.
 */
typedef struct {
	const int8_t *boxes;  /* [4][anchors]: centre x, centre y, width, height */
	const int8_t *scores; /* [classes][anchors]: probability 0..1 */
	uint32_t anchors;
	uint32_t classes;
	cfd_quant_t box_quant; /* in input pixels */
	cfd_quant_t score_quant;
} cfd_network_output_t;

typedef struct {
	float confidence; /* lowest score that counts, 0..1 */
	float overlap;    /* boxes of one class that overlap more are merged, 0..1 */
	/*
	 * One lowest score per class, used instead of 'confidence', or NULL. A limit above 1 switches the
	 * class off. Do not apply such limits to the result instead: a cell reports one class, so a class
	 * that stays below its own limit would hide a fault that is above its own.
	 */
	const float *class_confidence;
} cfd_limits_t;

typedef struct {
	int16_t left, top;     /* first pixel inside the box */
	int16_t right, bottom; /* first pixel outside the box */
	float score;
	uint8_t class_id;
} cfd_fault_t;

/*
 * Difference between the light and the dark parts of a frame, 0 to 255. Returns
 * a negative cfd_status_t for a wrong argument.
 *
 * Call it before the network. A covered lens, a dead sensor or a light that is
 * off gives a frame without content, and the network finds no fault in it. A
 * chip that nobody saw would pass as good.
 */
int32_t cfd_frame_contrast(const uint16_t *frame, size_t stride, uint32_t width, uint32_t height);

/* Below this, a frame shows nothing. */
#define CFD_LOWEST_CONTRAST 5

/* Fits the frame into the network input and keeps its proportions. */
cfd_status_t cfd_letterbox_init(cfd_letterbox_t *box, uint32_t frame_width, uint32_t frame_height,
				uint32_t input_width, uint32_t input_height);

/*
 * Scales an RGB565 frame and writes the network input as [height][width][RGB].
 * 'stride' is the number of pixels from one frame line to the next. 'quant'
 * describes the input for pixel values from 0 to 1.
 */
cfd_status_t cfd_preprocess_rgb565(const uint16_t *frame, size_t stride, const cfd_letterbox_t *box,
				   cfd_quant_t quant, int8_t *input, size_t input_size);

/*
 * Turns the network output into a list of faults, best score first. Returns
 * the number of faults written, or a negative cfd_status_t.
 */
int32_t cfd_postprocess(const cfd_network_output_t *output, const cfd_letterbox_t *box,
			cfd_limits_t limits, cfd_fault_t *faults, uint32_t max_faults);

/* Name of a class, or "unknown". */
const char *cfd_class_name(uint32_t class_id);

/*
 * Writes one log line, such as "crack 87% at 120,64 size 32x18". Returns the
 * length, or CFD_ERR_SIZE when it does not fit.
 */
int32_t cfd_format_fault(const cfd_fault_t *fault, char *text, size_t size);

#ifdef __cplusplus
}
#endif

#endif
