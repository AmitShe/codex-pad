#pragma once
#include <stdint.h>

extern uint8_t control_master;
void control_init(void);
void control_tick(void);
void control_report(__xdata uint8_t *packet);
