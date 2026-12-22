#include <config.h>
#include <gpio.h>
#include <control_state.h>

// One tick is 5 ms. A release counter and measured hold time survive host polls.
uint8_t control_master = 160;
static uint8_t locked;
static uint8_t stable;
static uint8_t armed;
static __xdata uint8_t history[4];
static __xdata uint8_t releases[3];
static __xdata uint16_t hold_ticks[3];
static __xdata uint16_t last_hold[3];
static uint8_t encoder_history;
static uint8_t encoder_down;

void control_init(void) {
  uint8_t i;
  PIN_input_PU(PIN_KEY1);
  PIN_input_PU(PIN_KEY2);
  PIN_input_PU(PIN_KEY3);
  PIN_input_PU(PIN_ENC_SW);
  PIN_input_PU(PIN_ENC_A);
  PIN_input_PU(PIN_ENC_B);
  locked = 0;
  stable = 0;
  armed = 0;
  encoder_history = 0;
  encoder_down = 0;
  for (i = 0; i < 4; i++)
    history[i] = 0;
  for (i = 0; i < 3; i++) {
    releases[i] = 0;
    hold_ticks[i] = 0;
    last_hold[i] = 0;
  }
}

static void control_key(uint8_t index, uint8_t down) {
  uint8_t bit = 1 << index;
  history[index] = ((history[index] << 1) | down) & 7;
  if (history[index] == 7 && !(stable & bit)) {
    stable |= bit;
    if (index == 3) {
      locked = !locked;
      armed = 0;
    } else if (!locked) {
      armed |= bit;
      hold_ticks[index] = 0;
    }
  }
  if (index < 3 && (stable & bit) && (armed & bit) && hold_ticks[index] < 65535U)
    hold_ticks[index]++;
  if (history[index] == 0 && (stable & bit)) {
    stable &= ~bit;
    if (index < 3 && (armed & bit) && !locked) {
      releases[index]++;
      last_hold[index] = hold_ticks[index];
    }
    armed &= ~bit;
  }
}

static void control_encoder(void) {
  encoder_history = ((encoder_history << 1) | !PIN_read(PIN_ENC_A)) & 3;
  if (encoder_history == 3 && !encoder_down) {
    encoder_down = 1;
    if (PIN_read(PIN_ENC_B)) {
      control_master = control_master > 239 ? 255 : control_master + 16;
    } else {
      control_master = control_master < 24 ? 8 : control_master - 16;
    }
  } else if (encoder_history == 0) {
    encoder_down = 0;
  }
}

void control_tick(void) {
  control_key(0, !PIN_read(PIN_KEY1));
  control_key(1, !PIN_read(PIN_KEY2));
  control_key(2, !PIN_read(PIN_KEY3));
  control_key(3, !PIN_read(PIN_ENC_SW));
  control_encoder();
}

void control_report(__xdata uint8_t *packet) {
  uint8_t i;
  packet[2] = stable & 0x0f;
  packet[3] = locked;
  packet[4] = control_master;
  for (i = 0; i < 3; i++) {
    packet[5 + i] = releases[i];
    packet[8 + 2 * i] = (uint8_t)last_hold[i];
    packet[9 + 2 * i] = (uint8_t)(last_hold[i] >> 8);
  }
}
