/* SPDX-License-Identifier: MIT */

#include "cfd/cfd.h"

#include <math.h>

typedef struct {
	float left, top, right, bottom; /* in input pixels */
	uint32_t anchor;
	int8_t score;
	uint8_t class_id;
} candidate_t;

static int quant_is_valid(cfd_quant_t quant)
{
	return quant.scale > 0.0f && isfinite(quant.scale) && quant.zero_point >= -128 &&
	       quant.zero_point <= 127;
}

static float real_value(int8_t stored, cfd_quant_t quant)
{
	return (float)(stored - quant.zero_point) * quant.scale;
}

/* Lowest stored score that is not below the wanted confidence, 128 if none. */
static int32_t lowest_score(float confidence, cfd_quant_t quant)
{
	int32_t stored;

	for (stored = -128; stored <= 127; stored++)
		if (real_value((int8_t)stored, quant) >= confidence)
			break;
	return stored;
}

/* Best first. The anchor decides between equal scores, so results repeat. */
static int is_better(const candidate_t *a, const candidate_t *b)
{
	return a->score != b->score ? a->score > b->score : a->anchor < b->anchor;
}

/* Keeps 'list' sorted and drops the worst entry when it is full. */
static uint32_t insert(candidate_t *list, uint32_t count, const candidate_t *next)
{
	uint32_t at;

	if (count == CFD_MAX_CANDIDATES) {
		if (!is_better(next, &list[count - 1u]))
			return count;
		count--;
	}
	for (at = count; at > 0u && is_better(next, &list[at - 1u]); at--)
		list[at] = list[at - 1u];
	list[at] = *next;
	return count + 1u;
}

static float overlap_of(const candidate_t *a, const candidate_t *b)
{
	float width = fminf(a->right, b->right) - fmaxf(a->left, b->left);
	float height = fminf(a->bottom, b->bottom) - fmaxf(a->top, b->top);
	float shared, total;

	if (width <= 0.0f || height <= 0.0f)
		return 0.0f;
	shared = width * height;
	total = (a->right - a->left) * (a->bottom - a->top) +
		(b->right - b->left) * (b->bottom - b->top) - shared;
	return shared / total;
}

/* From input pixels to frame pixels, limited to the frame. */
static int16_t to_frame(float at, uint32_t pad, uint32_t scaled, uint32_t frame)
{
	float value = roundf((at - (float)pad) * (float)frame / (float)scaled);

	if (value < 0.0f)
		value = 0.0f;
	if (value > (float)frame)
		value = (float)frame;
	return (int16_t)value;
}

int32_t cfd_postprocess(const cfd_network_output_t *output, const cfd_letterbox_t *box,
			cfd_limits_t limits, cfd_fault_t *faults, uint32_t max_faults)
{
	candidate_t list[CFD_MAX_CANDIDATES];
	uint32_t count = 0, kept = 0, anchor, i, j;
	int32_t written = 0;
	int16_t lowest[255];

	if (output == NULL || box == NULL || faults == NULL || output->boxes == NULL ||
	    output->scores == NULL || output->anchors == 0u || output->classes == 0u ||
	    output->classes > 255u || max_faults == 0u || box->scaled_width == 0u ||
	    box->scaled_height == 0u || !quant_is_valid(output->box_quant) ||
	    !quant_is_valid(output->score_quant) ||
	    (limits.class_confidence == NULL && !(limits.confidence >= 0.0f && limits.confidence <= 1.0f)) ||
	    !(limits.overlap >= 0.0f && limits.overlap <= 1.0f))
		return CFD_ERR_ARGUMENT;

	for (i = 0; i < output->classes; i++) {
		float wanted = limits.class_confidence != NULL ? limits.class_confidence[i] : limits.confidence;

		if (!(wanted >= 0.0f)) /* also not a number */
			return CFD_ERR_ARGUMENT;
		lowest[i] = (int16_t)lowest_score(wanted, output->score_quant);
	}

	for (anchor = 0; anchor < output->anchors; anchor++) {
		const int8_t *score = output->scores + anchor;
		const int8_t *part = output->boxes + anchor;
		candidate_t next = {.anchor = anchor};
		int found = 0;
		float centre_x, centre_y, width, height;
		uint32_t class_id;

		/* The best class among those that reach their limit */
		for (class_id = 0; class_id < output->classes; class_id++, score += output->anchors)
			if (*score >= lowest[class_id] && (!found || *score > next.score)) {
				next.score = *score;
				next.class_id = (uint8_t)class_id;
				found = 1;
			}
		if (!found)
			continue;

		centre_x = real_value(part[0], output->box_quant);
		centre_y = real_value(part[(size_t)output->anchors], output->box_quant);
		width = real_value(part[2u * (size_t)output->anchors], output->box_quant);
		height = real_value(part[3u * (size_t)output->anchors], output->box_quant);
		if (width <= 0.0f || height <= 0.0f)
			continue;

		next.left = centre_x - width / 2.0f;
		next.top = centre_y - height / 2.0f;
		next.right = centre_x + width / 2.0f;
		next.bottom = centre_y + height / 2.0f;
		count = insert(list, count, &next);
	}

	/* The best box of a class removes the weaker ones that overlap it. */
	for (i = 0; i < count; i++) {
		for (j = 0; j < kept; j++)
			if (list[j].class_id == list[i].class_id &&
			    overlap_of(&list[j], &list[i]) > limits.overlap)
				break;
		if (j == kept)
			list[kept++] = list[i];
	}

	for (i = 0; i < kept && (uint32_t)written < max_faults; i++) {
		cfd_fault_t fault = {
			.left = to_frame(list[i].left, box->pad_left, box->scaled_width, box->frame_width),
			.top = to_frame(list[i].top, box->pad_top, box->scaled_height, box->frame_height),
			.right = to_frame(list[i].right, box->pad_left, box->scaled_width, box->frame_width),
			.bottom = to_frame(list[i].bottom, box->pad_top, box->scaled_height, box->frame_height),
			.score = real_value(list[i].score, output->score_quant),
			.class_id = list[i].class_id,
		};

		/* A box that lies fully in the grey border is not a fault. */
		if (fault.left < fault.right && fault.top < fault.bottom)
			faults[written++] = fault;
	}
	return written;
}
