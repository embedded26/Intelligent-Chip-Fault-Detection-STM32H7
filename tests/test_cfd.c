/* SPDX-License-Identifier: MIT */
/* Runs on a PC and on an emulated Cortex-M7. */

#include "cfd/cfd.h"

#include <stdio.h>
#include <string.h>

static int failures, checks;

#define CHECK(condition)                                                        \
	do {                                                                    \
		checks++;                                                       \
		if (!(condition)) {                                             \
			failures++;                                             \
			printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #condition); \
		}                                                               \
	} while (0)

#define ANCHORS 200u
#define SIDE 64u

static const cfd_quant_t unit = {1.0f, 0};
static const cfd_quant_t image_quant = {1.0f / 255.0f, -128};
static const cfd_quant_t score_quant = {1.0f / 256.0f, -128};
static const cfd_limits_t limits = {0.5f, 0.45f, NULL};

static int8_t boxes[4 * ANCHORS], scores[CFD_CLASS_COUNT * ANCHORS];
static uint16_t frame[128 * 128];
static int8_t input[SIDE * SIDE * 3 + 16];

static uint32_t next_random(void)
{
	static uint32_t state = 2463534242u;

	state ^= state << 13;
	state ^= state >> 17;
	state ^= state << 5;
	return state;
}

static cfd_network_output_t clear_output(void)
{
	cfd_network_output_t output = {boxes, scores, ANCHORS, CFD_CLASS_COUNT, unit, score_quant};

	memset(boxes, 0, sizeof(boxes));
	memset(scores, -128, sizeof(scores));
	return output;
}

static void put(uint32_t anchor, uint32_t class_id, int score_percent, int x, int y, int w, int h)
{
	boxes[anchor] = (int8_t)x;
	boxes[ANCHORS + anchor] = (int8_t)y;
	boxes[2 * ANCHORS + anchor] = (int8_t)w;
	boxes[3 * ANCHORS + anchor] = (int8_t)h;
	scores[class_id * ANCHORS + anchor] = (int8_t)(score_percent * 256 / 100 - 128);
}

static void test_letterbox(void)
{
	cfd_letterbox_t box;

	CHECK(cfd_letterbox_init(&box, 640, 480, 320, 320) == CFD_OK);
	CHECK(box.scaled_width == 320 && box.scaled_height == 240);
	CHECK(box.pad_left == 0 && box.pad_top == 40);

	CHECK(cfd_letterbox_init(&box, 480, 640, 320, 320) == CFD_OK);
	CHECK(box.scaled_width == 240 && box.pad_left == 40 && box.pad_top == 0);

	CHECK(cfd_letterbox_init(&box, 4096, 1, 32, 32) == CFD_OK);
	CHECK(box.scaled_height == 1);

	CHECK(cfd_letterbox_init(NULL, 1, 1, 1, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_letterbox_init(&box, 0, 1, 1, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_letterbox_init(&box, 4097, 1, 1, 1) == CFD_ERR_ARGUMENT);
}

static void test_preprocess(void)
{
	cfd_letterbox_t box;
	size_t i;

	/* Pure red fills the picture, grey fills the border. */
	for (i = 0; i < 128 * 128; i++)
		frame[i] = 0xf800;
	CHECK(cfd_letterbox_init(&box, 128, 64, SIDE, SIDE) == CFD_OK);
	memset(input, 77, sizeof(input));
	CHECK(cfd_preprocess_rgb565(frame, 128, &box, image_quant, input, SIDE * SIDE * 3) == CFD_OK);
	CHECK(input[0] == 114 - 128 && input[1] == 114 - 128 && input[2] == 114 - 128);
	i = (32u * SIDE + 32u) * 3u;
	CHECK(input[i] == 127 && input[i + 1] == -128 && input[i + 2] == -128);
	CHECK(input[SIDE * SIDE * 3] == 77); /* nothing behind the end */

	/* The pixels between the frame lines must not be used. */
	for (i = 0; i < 128 * 64; i++)
		frame[i] = i % 128 < 100 ? 0x07e0 : 0xffff;
	CHECK(cfd_letterbox_init(&box, 100, 50, SIDE, SIDE) == CFD_OK);
	CHECK(cfd_preprocess_rgb565(frame, 128, &box, image_quant, input, sizeof(input)) == CFD_OK);
	for (i = 16u * SIDE; i < 48u * SIDE; i++)
		if (input[3 * i] != -128 || input[3 * i + 1] != 127)
			break;
	CHECK(i == 48u * SIDE);

	CHECK(cfd_preprocess_rgb565(frame, 99, &box, image_quant, input, sizeof(input)) == CFD_ERR_ARGUMENT);
	CHECK(cfd_preprocess_rgb565(frame, 128, &box, image_quant, input, SIDE * SIDE * 3 - 1) == CFD_ERR_SIZE);
	CHECK(cfd_preprocess_rgb565(frame, 128, &box, (cfd_quant_t){0.0f, 0}, input, sizeof(input)) ==
	      CFD_ERR_ARGUMENT);
	CHECK(cfd_preprocess_rgb565(NULL, 128, &box, image_quant, input, sizeof(input)) == CFD_ERR_ARGUMENT);
}

static void test_postprocess(void)
{
	cfd_network_output_t output = clear_output();
	cfd_letterbox_t box;
	cfd_fault_t faults[8];

	CHECK(cfd_letterbox_init(&box, 128, 128, SIDE, SIDE) == CFD_OK);
	CHECK(cfd_postprocess(&output, &box, limits, faults, 8) == 0);

	put(3, CFD_CRACK, 90, 32, 32, 16, 8);
	put(7, CFD_CRACK, 80, 33, 32, 16, 8);   /* the same crack */
	put(9, CFD_SCRATCH, 70, 32, 32, 16, 8); /* another class, stays */
	put(11, CFD_CRACK, 60, 10, 10, 8, 8);   /* another place, stays */
	put(12, CFD_CRACK, 49, 50, 50, 8, 8);   /* below the limit */
	put(13, CFD_CRACK, 99, 50, 50, 0, 8);   /* no area */
	CHECK(cfd_postprocess(&output, &box, limits, faults, 8) == 3);
	CHECK(faults[0].class_id == CFD_CRACK && faults[1].class_id == CFD_SCRATCH);
	CHECK(faults[0].left == 48 && faults[0].right == 80);
	CHECK(faults[0].top == 56 && faults[0].bottom == 72);
	CHECK(faults[2].left == 12 && faults[2].bottom == 28);
	CHECK(cfd_postprocess(&output, &box, limits, faults, 1) == 1);
	CHECK(faults[0].class_id == CFD_CRACK);

	/* A box over the edge is cut, a box in the border is dropped. */
	CHECK(cfd_letterbox_init(&box, 128, 64, SIDE, SIDE) == CFD_OK);
	output = clear_output();
	put(0, CFD_BENT_PIN, 90, 0, 32, 20, 20);
	put(1, CFD_BENT_PIN, 80, 32, 4, 8, 8);
	CHECK(cfd_postprocess(&output, &box, limits, faults, 8) == 1);
	CHECK(faults[0].left == 0 && faults[0].right == 20);

	/* More hits than places: the best ones stay. */
	output = clear_output();
	for (uint32_t i = 0; i < ANCHORS; i++)
		put(i, i % CFD_CLASS_COUNT, i == ANCHORS - 1u ? 95 : 60, 20 + (int)(i % 25u), 32, 1, 1);
	CHECK(cfd_postprocess(&output, &box, limits, faults, 8) == 8);
	CHECK(faults[0].class_id == (ANCHORS - 1u) % CFD_CLASS_COUNT && faults[0].score > 0.9f);
}

static void test_contrast(void)
{
	size_t i;

	/* One brightness, whatever it is, and dark noise */
	for (i = 0; i < 128 * 128; i++)
		frame[i] = 0;
	CHECK(cfd_frame_contrast(frame, 128, 128, 128) == 0);
	for (i = 0; i < 128 * 128; i++)
		frame[i] = 0xffff;
	CHECK(cfd_frame_contrast(frame, 128, 128, 128) == 0);
	for (i = 0; i < 128 * 128; i++)
		frame[i] = next_random() % 2u ? 0x0020 : 0;
	CHECK(cfd_frame_contrast(frame, 128, 128, 128) < CFD_LOWEST_CONTRAST);

	/* Four broken pixels in a hundred are not content, ten are. */
	for (i = 0; i < 128 * 128; i++)
		frame[i] = i % 100 < 4 ? 0xffff : 0;
	CHECK(cfd_frame_contrast(frame, 128, 128, 128) == 0);
	for (i = 0; i < 128 * 128; i++)
		frame[i] = i % 100 < 10 ? 0xffff : 0;
	CHECK(cfd_frame_contrast(frame, 128, 128, 128) == 255);

	/* The pixels between the frame lines must not be used. */
	for (i = 0; i < 128 * 64; i++)
		frame[i] = i % 128 < 100 ? 0 : 0xffff;
	CHECK(cfd_frame_contrast(frame, 128, 100, 64) == 0);
	CHECK(cfd_frame_contrast(frame, 1, 1, 1) == 0);

	CHECK(cfd_frame_contrast(NULL, 1, 1, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_frame_contrast(frame, 1, 0, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_frame_contrast(frame, 9, 10, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_frame_contrast(frame, 5000, 4097, 1) == CFD_ERR_ARGUMENT);
}

static void test_limits_per_class(void)
{
	/* Bent pins count from 80 %, cracks from 40 %, and scratches never. */
	static const float lowest[CFD_CLASS_COUNT] = {0.5f, 0.8f, 2.0f, 0.4f, 0.5f};
	static const float negative[CFD_CLASS_COUNT] = {0.5f, 0.5f, -0.1f, 0.5f, 0.5f};
	const cfd_limits_t each = {0.0f, 0.45f, lowest}, wrong = {0.5f, 0.45f, negative};
	cfd_network_output_t output = clear_output();
	cfd_letterbox_t box;
	cfd_fault_t faults[8];

	CHECK(cfd_letterbox_init(&box, 128, 128, SIDE, SIDE) == CFD_OK);
	/* One cell sees a crack and, more strongly, something that must not be reported. */
	put(3, CFD_SCRATCH, 95, 32, 32, 16, 8);
	put(3, CFD_BENT_PIN, 70, 32, 32, 16, 8);
	put(3, CFD_CRACK, 45, 32, 32, 16, 8);
	put(4, CFD_CRACK, 39, 10, 10, 8, 8);
	CHECK(cfd_postprocess(&output, &box, each, faults, 8) == 1);
	CHECK(faults[0].class_id == CFD_CRACK && faults[0].score > 0.4f && faults[0].score < 0.5f);
	CHECK(cfd_postprocess(&output, &box, wrong, faults, 8) == CFD_ERR_ARGUMENT);
}

static void test_arguments(void)
{
	cfd_network_output_t output = clear_output(), bad;
	cfd_letterbox_t box;
	cfd_fault_t faults[1];

	CHECK(cfd_letterbox_init(&box, 128, 128, SIDE, SIDE) == CFD_OK);
	CHECK(cfd_postprocess(NULL, &box, limits, faults, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_postprocess(&output, NULL, limits, faults, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_postprocess(&output, &box, limits, faults, 0) == CFD_ERR_ARGUMENT);
	CHECK(cfd_postprocess(&output, &box, (cfd_limits_t){1.1f, 0.5f, NULL}, faults, 1) == CFD_ERR_ARGUMENT);
	CHECK(cfd_postprocess(&output, &box, (cfd_limits_t){0.5f, -0.1f, NULL}, faults, 1) == CFD_ERR_ARGUMENT);
	bad = output;
	bad.classes = 256;
	CHECK(cfd_postprocess(&bad, &box, limits, faults, 1) == CFD_ERR_ARGUMENT);
	bad = output;
	bad.score_quant.scale = 0.0f;
	CHECK(cfd_postprocess(&bad, &box, limits, faults, 1) == CFD_ERR_ARGUMENT);

	/* This quantisation cannot reach the wanted confidence. */
	bad = output;
	bad.score_quant = (cfd_quant_t){0.001f, 0};
	memset(scores, 127, sizeof(scores));
	CHECK(cfd_postprocess(&bad, &box, limits, faults, 1) == 0);
}

static void test_random_output(void)
{
	cfd_letterbox_t box;
	cfd_fault_t faults[16];

	for (int round = 0; round < 300; round++) {
		cfd_network_output_t output = clear_output();
		uint32_t width = 1u + next_random() % 4096u, height = 1u + next_random() % 4096u;
		int32_t count, ok = 1;

		for (size_t i = 0; i < sizeof(boxes); i++)
			boxes[i] = (int8_t)next_random();
		for (size_t i = 0; i < sizeof(scores); i++)
			scores[i] = (int8_t)next_random();
		CHECK(cfd_letterbox_init(&box, width, height, SIDE, SIDE) == CFD_OK);
		count = cfd_postprocess(&output, &box, limits, faults, 16);
		CHECK(count >= 0 && count <= 16);
		for (int32_t i = 0; i < count; i++) {
			const cfd_fault_t *f = &faults[i];

			ok &= f->left >= 0 && f->left < f->right && (uint32_t)f->right <= width;
			ok &= f->top >= 0 && f->top < f->bottom && (uint32_t)f->bottom <= height;
			ok &= f->score >= limits.confidence && f->class_id < CFD_CLASS_COUNT;
			ok &= i == 0 || faults[i - 1].score >= f->score;
		}
		CHECK(ok);
	}
}

static void test_report(void)
{
	cfd_fault_t fault = {120, 64, 152, 82, 0.874f, CFD_CRACK};
	char text[64];

	CHECK(cfd_format_fault(&fault, text, sizeof(text)) == 30);
	CHECK(strcmp(text, "crack 87% at 120,64 size 32x18") == 0);
	CHECK(cfd_format_fault(&fault, text, 10) == CFD_ERR_SIZE);
	CHECK(cfd_format_fault(NULL, text, 10) == CFD_ERR_ARGUMENT);
	CHECK(strcmp(cfd_class_name(CFD_MISSING_PIN), "missing_pin") == 0);
	CHECK(strcmp(cfd_class_name(CFD_CLASS_COUNT), "unknown") == 0);
}

int main(void)
{
	test_letterbox();
	test_preprocess();
	test_postprocess();
	test_contrast();
	test_limits_per_class();
	test_arguments();
	test_random_output();
	test_report();
	printf("%s: %d checks, %d failures\n", failures ? "FAIL" : "PASS", checks, failures);
	return failures != 0;
}
