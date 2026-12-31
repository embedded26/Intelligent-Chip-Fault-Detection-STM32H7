/* SPDX-License-Identifier: MIT */

#include "cfd/cfd.h"

#include <math.h>

#define MAX_SIDE 4096u

/* Grey level that YOLO uses around the image. */
#define PAD_VALUE 114

static uint32_t divide_rounded(uint32_t value, uint32_t by)
{
	return (value + by / 2u) / by;
}

cfd_status_t cfd_letterbox_init(cfd_letterbox_t *box, uint32_t frame_width, uint32_t frame_height,
				uint32_t input_width, uint32_t input_height)
{
	uint32_t width, height;

	if (box == NULL || frame_width == 0u || frame_height == 0u || input_width == 0u ||
	    input_height == 0u || frame_width > MAX_SIDE || frame_height > MAX_SIDE ||
	    input_width > MAX_SIDE || input_height > MAX_SIDE)
		return CFD_ERR_ARGUMENT;

	/* The side that needs the stronger reduction fills the input. */
	if (input_width * frame_height <= input_height * frame_width) {
		width = input_width;
		height = divide_rounded(frame_height * input_width, frame_width);
	} else {
		height = input_height;
		width = divide_rounded(frame_width * input_height, frame_height);
	}
	if (width == 0u)
		width = 1u;
	if (height == 0u)
		height = 1u;

	box->frame_width = (uint16_t)frame_width;
	box->frame_height = (uint16_t)frame_height;
	box->input_width = (uint16_t)input_width;
	box->input_height = (uint16_t)input_height;
	box->scaled_width = (uint16_t)width;
	box->scaled_height = (uint16_t)height;
	box->pad_left = (uint16_t)((input_width - width) / 2u);
	box->pad_top = (uint16_t)((input_height - height) / 2u);
	return CFD_OK;
}

static int8_t quantise(float value, cfd_quant_t quant)
{
	float stored = roundf(value / quant.scale) + (float)quant.zero_point;

	if (stored < -128.0f)
		return -128;
	if (stored > 127.0f)
		return 127;
	return (int8_t)stored;
}

/* Position of an output pixel centre in the frame, 16.16 fixed point. */
typedef struct {
	uint32_t first, second;
	uint32_t weight; /* of the second pixel, 0..256 */
} sample_t;

static sample_t sample_at(uint32_t position, uint32_t scaled, uint32_t frame)
{
	/* (position + 0.5) * frame / scaled - 0.5 */
	int64_t at = (((int64_t)(2u * position + 1u) * frame << 16) / (2 * (int64_t)scaled)) - 32768;
	sample_t s;

	if (at < 0)
		at = 0;
	s.first = (uint32_t)(at >> 16);
	if (s.first > frame - 1u)
		s.first = frame - 1u;
	s.second = s.first + 1u < frame ? s.first + 1u : s.first;
	s.weight = (uint32_t)((at & 0xffff) + 128) >> 8;
	return s;
}

/* The three colours of an RGB565 pixel as 8-bit values. */
static void unpack(uint16_t pixel, uint32_t rgb[3])
{
	uint32_t r = (uint32_t)pixel >> 11;
	uint32_t g = ((uint32_t)pixel >> 5) & 0x3fu;
	uint32_t b = (uint32_t)pixel & 0x1fu;

	rgb[0] = (r << 3) | (r >> 2);
	rgb[1] = (g << 2) | (g >> 4);
	rgb[2] = (b << 3) | (b >> 2);
}

int32_t cfd_frame_contrast(const uint16_t *frame, size_t stride, uint32_t width, uint32_t height)
{
	uint32_t count[256] = {0};
	uint32_t x, y, rgb[3], share, below = 0, above = 0;
	int32_t dark = 0, light = 255;

	if (frame == NULL || width == 0u || height == 0u || width > MAX_SIDE || height > MAX_SIDE || stride < width)
		return CFD_ERR_ARGUMENT;

	for (y = 0; y < height; y++)
		for (x = 0; x < width; x++) {
			unpack(frame[(size_t)y * stride + x], rgb);
			count[(77u * rgb[0] + 150u * rgb[1] + 29u * rgb[2]) >> 8]++;
		}

	/* The outer 5 % on both sides do not count, so that a few broken pixels are not content. */
	share = width * height / 20u;
	while ((below += count[dark]) <= share)
		dark++;
	while ((above += count[light]) <= share)
		light--;
	return light > dark ? light - dark : 0;
}

cfd_status_t cfd_preprocess_rgb565(const uint16_t *frame, size_t stride, const cfd_letterbox_t *box,
				   cfd_quant_t quant, int8_t *input, size_t input_size)
{
	int8_t table[256];
	uint32_t x, y, c;

	if (frame == NULL || box == NULL || input == NULL || box->scaled_width == 0u ||
	    box->scaled_height == 0u || stride < box->frame_width || !(quant.scale > 0.0f) ||
	    !isfinite(quant.scale))
		return CFD_ERR_ARGUMENT;
	if ((uint32_t)box->pad_left + box->scaled_width > box->input_width ||
	    (uint32_t)box->pad_top + box->scaled_height > box->input_height)
		return CFD_ERR_ARGUMENT;
	if (input_size < (size_t)box->input_width * box->input_height * 3u)
		return CFD_ERR_SIZE;

	for (c = 0; c < 256u; c++)
		table[c] = quantise((float)c / 255.0f, quant);

	for (y = 0; y < box->input_height; y++) {
		uint32_t row = y - box->pad_top;
		const uint16_t *upper, *lower;
		sample_t v;

		if (y < box->pad_top || row >= box->scaled_height) {
			for (x = 0; x < 3u * (uint32_t)box->input_width; x++)
				*input++ = table[PAD_VALUE];
			continue;
		}
		v = sample_at(row, box->scaled_height, box->frame_height);
		upper = frame + (size_t)v.first * stride;
		lower = frame + (size_t)v.second * stride;

		for (x = 0; x < box->input_width; x++) {
			uint32_t column = x - box->pad_left;
			uint32_t a[3], b[3], d[3], e[3];
			sample_t h;

			if (x < box->pad_left || column >= box->scaled_width) {
				for (c = 0; c < 3u; c++)
					*input++ = table[PAD_VALUE];
				continue;
			}
			h = sample_at(column, box->scaled_width, box->frame_width);
			unpack(upper[h.first], a);
			unpack(upper[h.second], b);
			unpack(lower[h.first], d);
			unpack(lower[h.second], e);
			for (c = 0; c < 3u; c++) {
				uint32_t top = a[c] * (256u - h.weight) + b[c] * h.weight;
				uint32_t bottom = d[c] * (256u - h.weight) + e[c] * h.weight;
				uint32_t mixed = top * (256u - v.weight) + bottom * v.weight;

				*input++ = table[(mixed + 32768u) >> 16];
			}
		}
	}
	return CFD_OK;
}
