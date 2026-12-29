/* SPDX-License-Identifier: MIT */
/* Smallest start code that lets the tests run on an emulated Cortex-M7. */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

extern uint32_t data_start[], data_end[], data_load[], bss_start[], bss_end[], stack_top[];
extern void initialise_monitor_handles(void);
extern void __libc_init_array(void);
int main(void);
void reset(void);
void _init(void);
void _init(void) {}
void _fini(void);
void _fini(void) {}

static void fault(void)
{
	static const char text[] = "FAIL: processor fault\n";
	register uint32_t call __asm__("r0") = 0x04; /* write a text */
	register const char *what __asm__("r1") = text;

	__asm__ volatile("bkpt 0xab" : "+r"(call) : "r"(what) : "memory");
	call = 0x18; /* leave the emulator with an error */
	what = (const char *)0x20023;
	__asm__ volatile("bkpt 0xab" : "+r"(call) : "r"(what) : "memory");
	for (;;)
		;
}

void reset(void)
{
	uint32_t *from = data_load, *to;

	/* Full access to the floating point unit. */
	*(volatile uint32_t *)0xe000ed88 |= 0xfu << 20;
	__asm__ volatile("dsb\n isb");

	for (to = data_start; to < data_end;)
		*to++ = *from++;
	for (to = bss_start; to < bss_end;)
		*to++ = 0;
	initialise_monitor_handles();
	__libc_init_array();
	exit(main());
}

__attribute__((section(".vectors"), used)) static void (*const vectors[16])(void) = {
	(void (*)(void))stack_top, reset, fault, fault, fault, fault, fault,
};
