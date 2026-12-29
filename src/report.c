/* SPDX-License-Identifier: MIT */

#include "cfd/cfd.h"

#include <stdio.h>

static const char *const names[CFD_CLASS_COUNT] = {
	[CFD_MISSING_PIN] = "missing_pin", [CFD_BENT_PIN] = "bent_pin",
	[CFD_SCRATCH] = "scratch",         [CFD_CRACK] = "crack",
	[CFD_MISALIGNMENT] = "misalignment",
};

const char *cfd_class_name(uint32_t class_id)
{
	return class_id < CFD_CLASS_COUNT ? names[class_id] : "unknown";
}

int32_t cfd_format_fault(const cfd_fault_t *fault, char *text, size_t size)
{
	int percent, length;

	if (fault == NULL || text == NULL || size == 0u)
		return CFD_ERR_ARGUMENT;

	/* Integers only: printf of a float would pull in much more code. */
	percent = fault->score >= 1.0f ? 100 : fault->score > 0.0f ? (int)(fault->score * 100.0f + 0.5f) : 0;
	length = snprintf(text, size, "%s %d%% at %d,%d size %dx%d", cfd_class_name(fault->class_id),
			  percent, fault->left, fault->top, fault->right - fault->left,
			  fault->bottom - fault->top);
	return length >= 0 && (size_t)length < size ? length : CFD_ERR_SIZE;
}
