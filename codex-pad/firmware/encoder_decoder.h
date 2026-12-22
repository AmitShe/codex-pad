#pragma once
#include <stdint.h>

typedef struct {
  uint8_t previous;
  int8_t edges;
} EncoderDecoder;

// Sample both contacts together. On this board, 11 -> 01 -> 00 -> 10 -> 11
// is clockwise. Bounce retraces edges and cancels; a skipped state discards
// the partial rotation. Change brightness only after a complete quadrature cycle.
static inline int8_t encoder_sample(EncoderDecoder *decoder, uint8_t state) {
  uint8_t previous = decoder->previous;
  uint8_t changed = previous ^ state;
  decoder->previous = state;
  if (changed == 0)
    return 0;
  if (changed == 3) {
    decoder->edges = 0;
    return 0;
  }
  decoder->edges += ((previous & 1) ^ (state >> 1)) ? 1 : -1;
  if (decoder->edges == 4) {
    decoder->edges = 0;
    return 1;
  }
  if (decoder->edges == -4) {
    decoder->edges = 0;
    return -1;
  }
  return 0;
}
