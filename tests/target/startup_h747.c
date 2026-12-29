/* SPDX-License-Identifier: MIT */
/*
 * Start code for the Cortex-M7 of an STM32H747. Text goes to USART1 (PA9), which the discovery board
 * connects to the USB serial port of its ST-LINK: 115200 baud, 8N1. Clocks stay as they are after reset.
 */

#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>

#define REG(address) (*(volatile uint32_t *)(address))

#define RCC_AHB4ENR  REG(0x580244e0u)
#define RCC_APB2ENR  REG(0x580244f0u)
#define GPIOA_MODER  REG(0x58020000u)
#define GPIOA_AFRH   REG(0x58020024u)
#define USART1_CR1   REG(0x40011000u)
#define USART1_BRR   REG(0x4001100cu)
#define USART1_ISR   REG(0x4001101cu)
#define USART1_TDR   REG(0x40011028u)
#define SCB_CPACR    REG(0xe000ed88u)

#define HSI_HZ 64000000u
#define TXE    (1u << 7)
#define TC     (1u << 6)

extern uint32_t data_start[], data_end[], data_load[], bss_start[], bss_end[], stack_top[];
extern uint8_t end[], heap_end[];
extern void __libc_init_array(void);
int main(void);
void reset(void);
void _init(void);
void _init(void) {}
void _fini(void);
void _fini(void) {}
int _write(int file, const char *text, int length);
void *_sbrk(ptrdiff_t increment);
void _exit(int status);

int _write(int file, const char *text, int length)
{
	(void)file;
	for (int i = 0; i < length; i++) {
		while (!(USART1_ISR & TXE))
			;
		USART1_TDR = (uint8_t)text[i];
	}
	return length;
}

void *_sbrk(ptrdiff_t increment)
{
	static uint8_t *top = end;
	uint8_t *previous = top;

	if (increment > heap_end - top)
		return (void *)-1;
	top += increment;
	return previous;
}

void _exit(int status)
{
	static const char passed[] = "EXIT 0\r\n", failed[] = "EXIT 1\r\n";

	(void)_write(1, status ? failed : passed, sizeof(passed) - 1);
	while (!(USART1_ISR & TC))
		;
	for (;;)
		__asm__ volatile("wfi");
}

static void fault(void)
{
	static const char text[] = "FAIL: processor fault\r\n";

	(void)_write(1, text, sizeof(text) - 1);
	_exit(1);
}

static void console_init(void)
{
	RCC_AHB4ENR |= 1u;
	RCC_APB2ENR |= 1u << 4;
	(void)RCC_APB2ENR;
	GPIOA_AFRH = (GPIOA_AFRH & ~(0xfu << 4)) | (7u << 4);
	GPIOA_MODER = (GPIOA_MODER & ~(3u << 18)) | (2u << 18);
	USART1_BRR = (HSI_HZ + 57600u) / 115200u;
	USART1_CR1 = (1u << 3) | 1u;
}

void reset(void)
{
	uint32_t *from = data_load, *to;

	/* Full access to the floating point unit. */
	SCB_CPACR |= 0xfu << 20;
	__asm__ volatile("dsb\n isb");

	for (to = data_start; to < data_end;)
		*to++ = *from++;
	for (to = bss_start; to < bss_end;)
		*to++ = 0;
	console_init();
	__libc_init_array();
	exit(main());
}

__attribute__((section(".vectors"), used)) static void (*const vectors[16])(void) = {
	(void (*)(void))stack_top, reset, fault, fault, fault, fault, fault,
};
