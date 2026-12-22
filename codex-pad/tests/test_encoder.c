#include <assert.h>
#include "../firmware/encoder_decoder.h"

static void expect_rotation(EncoderDecoder *decoder, const uint8_t *states,
                            unsigned length, int8_t direction) {
  unsigned steps = 0;
  for (unsigned i = 0; i < length; i++) {
    int8_t result = encoder_sample(decoder, states[i]);
    if (result) {
      assert(result == direction);
      steps++;
    }
  }
  assert(steps == 1);
}

int main(void) {
  EncoderDecoder decoder = {3, 0};
  const uint8_t clockwise[] = {1, 0, 2, 3};
  const uint8_t counterclockwise[] = {2, 0, 1, 3};
  // Consecutive fast rotations with only one sample per electrical state.
  for (unsigned i = 0; i < 100; i++)
    expect_rotation(&decoder, clockwise, sizeof(clockwise), 1);
  for (unsigned i = 0; i < 100; i++)
    expect_rotation(&decoder, counterclockwise, sizeof(counterclockwise), -1);

  // Bounce at both contacts returns to its previous phase before proceeding.
  const uint8_t bouncing[] = {1, 3, 1, 1, 0, 1, 0, 2, 0, 2, 3};
  expect_rotation(&decoder, bouncing, sizeof(bouncing), 1);

  // Partial movement followed by reversal does not change brightness.
  assert(encoder_sample(&decoder, 1) == 0);
  assert(encoder_sample(&decoder, 0) == 0);
  assert(encoder_sample(&decoder, 1) == 0);
  assert(encoder_sample(&decoder, 3) == 0);
  expect_rotation(&decoder, counterclockwise, sizeof(counterclockwise), -1);

  // A skipped (two-bit) electrical state discards any partial movement.
  assert(encoder_sample(&decoder, 1) == 0);
  assert(encoder_sample(&decoder, 2) == 0);
  assert(decoder.edges == 0);
  const uint8_t after_skip[] = {3, 1, 0, 2};
  expect_rotation(&decoder, after_skip, sizeof(after_skip), 1);
  return 0;
}
