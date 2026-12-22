#pragma once
#include <stdint.h>

extern volatile uint8_t control_master;
extern uint8_t control_idle_muted;
void control_init(void);
void control_tick(void);
void control_encoder_tick(void);
void control_set_idle_mode(uint8_t enabled);
void control_report(__xdata uint8_t *packet);
