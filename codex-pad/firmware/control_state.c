#include <config.h>
#include <gpio.h>
#include <control_state.h>
#include <encoder_decoder.h>

// One tick is 5 ms. A release counter and measured hold time survive host polls.
volatile uint8_t control_master = 160;
uint8_t control_idle_muted;
static uint8_t idle_mode;
static uint8_t locked;
static uint8_t stable;
static uint8_t armed;
static __xdata uint8_t history[4];
static __xdata uint8_t releases[3];
static __xdata uint16_t hold_ticks[3];
static __xdata uint16_t last_hold[3];
static EncoderDecoder encoder;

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
  idle_mode = 0;
  control_idle_muted = 0;
  encoder.previous = P3 & 3;
  encoder.edges = 0;
  for (i = 0; i < 4; i++)
    history[i] = 0;
  for (i = 0; i < 3; i++) {
    releases[i] = 0;
    hold_ticks[i] = 0;
    last_hold[i] = 0;
  }

  // Timer 2 auto-reload, internal Fsys/12 clock, approximately 2 kHz.
  // Sampling runs independently of the 5 ms lighting/key loop and USB waits.
  T2CON = 0;
  T2MOD &= ~(bT2_CLK | T2OE | bT2_CAP1_EN);
  RCAP2 = (uint16_t)(65536UL - FREQ_SYS / 12UL / 2000UL);
  T2COUNT = RCAP2;
  TF2 = 0;
  ET2 = 1;
  TR2 = 1;
}

void control_set_idle_mode(uint8_t enabled) {
  idle_mode = enabled;
  if (!idle_mode)
    control_idle_muted = 0;
}

static void control_key(uint8_t index, uint8_t down) {
  uint8_t bit = 1 << index;
  history[index] = ((history[index] << 1) | down) & 7;
  if (history[index] == 7 && !(stable & bit)) {
    stable |= bit;
    if (index == 3) {
      if (idle_mode)
        control_idle_muted = !control_idle_muted;
      else {
        locked = !locked;
        armed = 0;
      }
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

void control_encoder_tick(void) {
  // PIN_ENC_A=P3.1 and PIN_ENC_B=P3.0 in the verified PCB mapping.
  int8_t step = encoder_sample(&encoder, P3 & 3);
  if (step > 0)
    control_master = control_master > 239 ? 255 : control_master + 16;
  else if (step < 0)
    control_master = control_master < 24 ? 8 : control_master - 16;
}

void control_tick(void) {
  control_key(0, !PIN_read(PIN_KEY1));
  control_key(1, !PIN_read(PIN_KEY2));
  control_key(2, !PIN_read(PIN_KEY3));
  control_key(3, !PIN_read(PIN_ENC_SW));
}

void control_report(__xdata uint8_t *packet) {
  uint8_t i;
  packet[2] = stable & 0x0f;
  packet[3] = locked;
  packet[4] = control_master;
  packet[15] = control_idle_muted;
  for (i = 0; i < 3; i++) {
    packet[5 + i] = releases[i];
    packet[8 + 2 * i] = (uint8_t)last_hold[i];
    packet[9 + 2 * i] = (uint8_t)(last_hold[i] >> 8);
  }
}
