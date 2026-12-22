#!/usr/bin/env python3
"""Build Codex Pad 1.1.1 against the pinned Tastierino source."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

here = Path(__file__).resolve().parent
root = here.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--upstream', type=Path, default=root / 'local-tooling/tastierino-source',
                    help='Path to the pinned Tastierino checkout (containing firmware/)')
parser.add_argument('--output', type=Path, default=root / 'local-tooling/codex-pad-firmware',
                    help='Build directory for the generated firmware')
parser.add_argument('--sdcc-bin', type=Path, default=root / 'local-tooling/sdcc/sdcc/4.6.0_1/bin',
                    help='Optional directory containing the SDCC toolchain')
args = parser.parse_args()
upstream = args.upstream.resolve() / 'firmware'
out = args.output.resolve()
if not (upstream / '3keys_1knob.bin').is_file():
    parser.error('Missing Tastierino checkout. See docs/installation.md for the pinned commit.')
if out == upstream or upstream in out.parents:
    parser.error('Choose a build directory outside the upstream firmware directory.')
expected = 'dcd97ab62747b00332ba945ddd55f731d41d5bdc70606378d1477392771a01e3'
if hashlib.sha256((upstream / '3keys_1knob.bin').read_bytes()).hexdigest() != expected:
    raise RuntimeError('Unexpected upstream firmware snapshot')
shutil.copytree(upstream, out, dirs_exist_ok=True)
for name in ('control_state.c', 'control_state.h'):
    shutil.copy2(here / name, out / 'include' / name)

def edit(name, changes):
    path = out / name
    source = path.read_text()
    for old, new in changes:
        if source.count(old) != 1:
            raise RuntimeError(f'Unexpected source in {name}: {old[:60]}')
        source = source.replace(old, new)
    path.write_text(source)

edit('include/protocol.h', [
    ('#define PROTOCOL_VERSION      7', '#define PROTOCOL_VERSION      8'),
    ('#define FW_VERSION_MINOR      0', '#define FW_VERSION_MINOR      1'),
    ('#define CMD_GET_VERSION       0x11', '#define CMD_GET_PAD_STATE     0x12\n#define CMD_SET_PAD_FRAME     0x13\n#define CMD_GET_VERSION       0x11'),
])
main = (out / '3keys_1knob.c').read_text()
start = main.index('    key_sm_debounced(0, !PIN_read(PIN_KEY1), 0);')
end = main.index('    raw_handle();', start)
loop = main[start:end]
edit('3keys_1knob.c', [
    ('#include <config.h>', '#include <config.h>\n#include <control_state.h>'),
    ('  case CMD_GET_VERSION:', '''  case CMD_GET_PAD_STATE:
    if (!raw_require(command, count, 2))
      break;
    step = rawPacket[1];
    raw_response(command, STATUS_OK);
    control_report(rawPacket);
    rawPacket[14] = step;
    break;

  case CMD_SET_PAD_FRAME:
    if (!raw_require(command, count, 14))
      break;
    step = rawPacket[1];
    for (i = 0; i < LED_COUNT; i++) {
      light_set_rgb_led(i, rawPacket[2 + i * 3], rawPacket[3 + i * 3],
                        rawPacket[4 + i * 3]);
      light_set_brightness_led(i, rawPacket[11 + i]);
    }
    light_commit_pad_frame();
    raw_response(command, STATUS_OK);
    rawPacket[2] = step;
    break;

  case CMD_GET_VERSION:'''),
    ('  key_sm_init();\n  light_init();', '  key_sm_init();\n  control_init();\n  light_init();'),
    ('void main(void) {\n  uint8_t i;\n  uint8_t layer;', 'void main(void) {\n  uint8_t i;'),
    (loop, '    control_tick();\n\n'),
])
edit('include/light_ctrl.c', [
    ('#include <light_ctrl.h>', '#include <light_ctrl.h>\n#include <control_state.h>'),
    ('static void neo_update(void) {', '''// Dedicated animation frames contain their complete RGB and brightness state.
// The legacy per-change dip must not accumulate across streamed frames.
void light_commit_pad_frame(void) {
  uint8_t i;
  commit_show_all();
  out_pending_mask = 0;
  out_dirty = 0;
  out_settle = 0;
  idle_ticks = 0;
  pulse_en = 0;
  cpulse_en = 0;
  auto_off_en = 0;
  for (i = 0; i < LED_COUNT; i++) {
    pulse_t[i] = 0;
    fade_active[i] = 0;
    led_fade[i] = U8_FULL_SCALE;
    led_fade_tgt[i] = U8_FULL_SCALE;
  }
}

static void neo_update(void) {'''),
    ('''  EA = 0;
  for (i = 0; i < LED_COUNT; i++)
    NEO_writeRawColor(nr[i], ng[i], nb[i]);''', '''  // Scale master brightness after gamma correction to keep low settings visible.
  for (i = 0; i < LED_COUNT; i++) {
    nr[i] = u8_mul_scale(nr[i], control_master);
    ng[i] = u8_mul_scale(ng[i], control_master);
    nb[i] = u8_mul_scale(nb[i], control_master);
  }

  EA = 0;
  for (i = 0; i < LED_COUNT; i++)
    NEO_writeRawColor(nr[i], ng[i], nb[i]);'''),
])
edit('include/light_ctrl.h', [
    ('void light_tick(void);', 'void light_commit_pad_frame(void);\nvoid light_tick(void);'),
])
env = os.environ.copy()
compiler = args.sdcc_bin.resolve()
env['PATH'] = str(compiler) + os.pathsep + env['PATH']
if not shutil.which('sdcc', path=env['PATH']):
    raise RuntimeError('SDCC compiler missing. Install SDCC and add it to PATH, or pass --sdcc-bin.')
subprocess.run(['make', 'clean'], cwd=out, env=env, check=True)
subprocess.run(['make', 'all'], cwd=out, env=env, check=True)
image = out / '3keys_1knob.bin'
if not 0 < image.stat().st_size <= 0x3800:
    raise RuntimeError('Application image does not fit CH552 flash')
print(f'{image}: {image.stat().st_size} bytes, SHA-256 {hashlib.sha256(image.read_bytes()).hexdigest()}')
