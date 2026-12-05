#ifndef POTETO_KEY3_I2S_H
#define POTETO_KEY3_I2S_H

#include <stddef.h>
#include <stdint.h>

/* RX only. Does not start the speaker and does not call bsp_i2c_init. */
int poteto_i2s_open(void);

/* Copies PCM the microphone DMA already delivered.
   A short read that timed out is kept. n is 0 when nothing valid arrived. */
void poteto_i2s_read(uint8_t *dst, size_t cap, size_t *n);

#endif
