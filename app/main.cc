/* SPDX-License-Identifier: MIT */
/*
 * Finds faults in the test pictures, from the camera format to the list of faults, and prints them on
 * the serial port. It runs on the Cortex-M7 of an STM32H747 with the memory inside the chip alone.
 *
 * tests/target/detect.robot runs it on an emulated STM32H747I-DISCO and compares every byte that the
 * network returns with the result on a PC.
 */

#include <cstdio>

#include "cfd/cfd.h"
#include "network.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"

extern "C" const uint8_t network_file[];
extern "C" const uint8_t frame_faulty[], frame_good[];

/* The C++ runtime asks for it. The program never ends, so nothing is destroyed. */
extern "C" void *__dso_handle;
void *__dso_handle = nullptr;

namespace {

/* Values between the layers, and what lasts for the whole run. app/stm32h747.ld places them. */
constexpr size_t LAYERS_SIZE = 512 * 1024, LASTING_SIZE = 96 * 1024;
alignas(16) __attribute__((section(".layers"))) uint8_t layers[LAYERS_SIZE];
alignas(16) __attribute__((section(".lasting"))) uint8_t lasting[LASTING_SIZE];

/* The network was trained on photographs of circuit boards and chips, see model/README.md. */
const char *const LABELS[] = {NETWORK_LABELS};
constexpr uint32_t CLASSES = sizeof(LABELS) / sizeof(LABELS[0]);
constexpr float LOWEST[CLASSES] = {NETWORK_LIMITS_CHIPS};
constexpr float OVERLAP = 0.45f;

uint32_t crc32(uint32_t crc, const void *data, size_t size)
{
	const auto *byte = static_cast<const uint8_t *>(data);

	for (crc = ~crc; size > 0; size--) {
		crc ^= *byte++;
		for (int bit = 0; bit < 8; bit++)
			crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1u)));
	}
	return ~crc;
}

cfd_quant_t quant_of(const TfLiteTensor *tensor)
{
	return {tensor->params.scale, tensor->params.zero_point};
}

bool inspect(tflite::MicroInterpreter &network, const char *name, const uint8_t *file)
{
	/* Two 16-bit numbers for width and height, then the pixels as RGB565. */
	const auto *frame = reinterpret_cast<const uint16_t *>(file);
	const uint32_t width = frame[0], height = frame[1];
	TfLiteTensor *input = network.input(0);
	const TfLiteTensor *boxes = network.output(0), *scores = network.output(1);
	cfd_letterbox_t fit;
	cfd_fault_t faults[32];

	/* Scores end at 1, so their step is the smaller one. */
	if (scores->params.scale > boxes->params.scale) {
		scores = network.output(0);
		boxes = network.output(1);
	}

	/* Nothing to see is not the same as no fault. */
	if (cfd_frame_contrast(frame + 2, width, width, height) < CFD_LOWEST_CONTRAST) {
		printf("%s shows nothing, check the lens and the light\n", name);
		return false;
	}
	if (cfd_letterbox_init(&fit, width, height, static_cast<uint32_t>(input->dims->data[2]),
			       static_cast<uint32_t>(input->dims->data[1])) != CFD_OK)
		return false;

	/* The network counts pixels from -1 to 1, the library from 0 to 1. */
	cfd_quant_t quant = quant_of(input);
	quant = {quant.scale / 2.0f, quant.zero_point - static_cast<int32_t>(1.0f / quant.scale + 0.5f)};
	if (cfd_preprocess_rgb565(frame + 2, width, &fit, quant, input->data.int8, input->bytes) != CFD_OK)
		return false;
	printf("%s input %08lx\n", name, static_cast<unsigned long>(crc32(0, input->data.int8, input->bytes)));

	if (network.Invoke() != kTfLiteOk)
		return false;
	printf("%s boxes %08lx scores %08lx\n", name,
	       static_cast<unsigned long>(crc32(0, boxes->data.int8, boxes->bytes)),
	       static_cast<unsigned long>(crc32(0, scores->data.int8, scores->bytes)));

	const cfd_network_output_t output = {boxes->data.int8, scores->data.int8,
					     static_cast<uint32_t>(scores->dims->data[2]), CLASSES,
					     quant_of(boxes), quant_of(scores)};
	const int32_t count = cfd_postprocess(&output, &fit, {0.0f, OVERLAP, LOWEST}, faults, 32);
	if (count < 0)
		return false;
	for (int32_t i = 0; i < count; i++)
		printf("%s fault %s %d%% at %d,%d size %dx%d\n", name, LABELS[faults[i].class_id],
		       static_cast<int>(faults[i].score * 100.0f + 0.5f), faults[i].left, faults[i].top,
		       faults[i].right - faults[i].left, faults[i].bottom - faults[i].top);
	printf("%s faults %ld\n", name, static_cast<long>(count));
	return true;
}

} /* namespace */

int main()
{
	/* TensorFlow Lite Micro trusts the file. A damaged one must not decide about a board. */
	if (crc32(0, network_file, NETWORK_SIZE) != NETWORK_CRC32) {
		printf("FAIL: the network file is damaged\n");
		return 1;
	}

	const tflite::Model *model = tflite::GetModel(network_file);
	static tflite::MicroMutableOpResolver<9> operations;

	operations.AddConv2D();
	operations.AddDepthwiseConv2D();
	operations.AddResizeNearestNeighbor();
	operations.AddConcatenation();
	operations.AddAdd();
	operations.AddLogistic();
	operations.AddReshape();
	operations.AddStridedSlice();
	operations.AddTranspose();

	/* The SRAM of domain D2 has no clock after reset: SRAM1 and SRAM2 in RCC_AHB2ENR. */
	auto *const clocks = reinterpret_cast<volatile uint32_t *>(0x580244dcu);
	*clocks = *clocks | 3u << 29;
	(void)*clocks;

	static tflite::MicroInterpreter network(
		model, operations, tflite::MicroAllocator::Create(lasting, LASTING_SIZE, layers, LAYERS_SIZE));
	if (model->version() != TFLITE_SCHEMA_VERSION || network.AllocateTensors() != kTfLiteOk) {
		printf("FAIL: the network does not start\n");
		return 1;
	}
	printf("memory %u bytes\n", static_cast<unsigned>(network.arena_used_bytes()));

	if (!inspect(network, "faulty", frame_faulty) || !inspect(network, "good", frame_good)) {
		printf("FAIL: inspection stopped\n");
		return 1;
	}
	printf("PASS\n");
	return 0;
}
