# Dedicated firmware and HID protocol

Codex Pad firmware 1.1.2 extends Tastierino firmware 1.0.1 at commit `c14452609c5fd81f97be864398992ab433961177`. The original control implementation is in [control_state.c](../codex-pad/firmware/control_state.c), and [build.py](../codex-pad/firmware/build.py) applies the light controller and transport changes to the pinned dependency.

## Tested hardware mapping

The pin names refer to the GPIO names in the pinned upstream configuration. Verify these on other PCB revisions.

| Function | GPIO |
| --- | --- |
| RGB data | P3.4 |
| Key 1 | P1.1 |
| Key 2 | P1.7 |
| Key 3 | P1.6 |
| Encoder switch | P3.3 |
| Encoder A / B | P3.1 / P3.0 |

The controller scans inputs every 5 ms, debounces over three samples, and increments a per-key release counter with its final hold time. Timer 2 samples both encoder contacts together at approximately 2 kHz. A quadrature decoder changes the master brightness only after a complete valid cycle, rejecting invalid transitions and cancelling contact bounce. A debounced encoder press toggles the lock except while the host has selected idle lighting mode. In idle mode the press toggles temporary lighting mute. Dedicated firmware suppresses ordinary keyboard/media reports. The master brightness multiplier is applied after gamma correction.

## Raw HID transport

Filter for USB VID/PID `1189:8890`, product `CH552 RGB MacroPad`, vendor usage page `0xFF60`. Reports are 32 bytes. On macOS, add a leading zero report ID for writes; read the feature report with report ID 0 and remove the leading report ID if present. Multibyte fields use little endian. The response command is the request command ORed with `0x80`; status zero indicates success.

Existing Tastierino commands remain supported. Refer to the [pinned upstream protocol](https://github.com/iamvaleriofantozzi/Tastierino/blob/c14452609c5fd81f97be864398992ab433961177/docs/05-protocollo-raw-hid.md).

### GET_PAD_STATE (0x12)

Request: byte 0 = command, byte 1 = caller nonce.

| Response bytes | Meaning |
| --- | --- |
| 0–1 | Response command, status |
| 2 | Debounced press mask: key bits 0–2 and encoder switch bit 3 |
| 3 | Lock flag |
| 4 | Master brightness (0–255) |
| 5–7 | Release counters, modulo 256, physical device order |
| 8–13 | Three unsigned 16-bit final hold durations in units of 5 ms |
| 14 | Echoed nonce |
| 15 | Idle lighting muted (0/1, firmware 1.1.2+) |

### SET_PAD_FRAME (0x13)

| Request bytes | Meaning |
| --- | --- |
| 0–1 | Command, caller nonce |
| 2–10 | Three consecutive RGB triplets in device order |
| 11–13 | Three independent brightness values |
| 14 | Flags, bit 0 = idle lighting mode (firmware 1.1.2+; older builds ignore this byte) |
| 15–31 | Padding |

Response bytes 0–2 contain the response command, status, and echoed nonce. Each frame commits directly to the lighting controller, cancelling legacy fade/effect transitions that could dim repeated updates. No configuration writes are needed for animation. A frame clearing the idle-mode flag automatically clears idle mute and restores the selected master brightness. Lock state is preserved. Firmware 1.1.2 is backward-compatible with protocol-8 hosts that zero-pad the frame.

## Host behavior

The local controller maintains a queue of actionable requests. It samples release counters, waits for a new request's colors to settle and existing key presses to be released, and processes one released key at a time. The hold duration controls persistent-answer confirmation. Changing keyboard orientation reverses the transmitted frame and the device-to-display key index together.

The app uses localhost HTTP at `127.0.0.1:8767`, with an ephemeral per-process token in a mode-0600 local file. A Swift AppKit/WebKit shell renders the web dashboard and floating question panel. The explicit Codex question MCP bridge and permission hook submit and poll requests by ID.

No global keystroke capture is used. Generic Codex questions observed in local logs without a supported answer path are displayed with a link to their original conversation.

## Verification

- Dedicated firmware 1.1.2, 13,331 bytes, SHA-256 `1af1d9314dfb32ad9858511b501867a3482790b1619f1288e9333133f90e81de`. Version 1.1.1 (12,871 bytes, SHA-256 `cc1ce0c0b9b10a083730d0b15f07c43f3ebeb678b38615e82e385cc51fd6315b`) remains the previous verified firmware.
- Rebuilt from a fresh checkout of the pinned upstream revision with SDCC 4.6.0; byte-for-byte match to the image verified on hardware.
- Physical test confirmed independent colors, release selection, prolonged press and left-dial mapping. With firmware 1.1.2, the user confirmed fast clockwise and counterclockwise brightness adjustment and the prominent question lock banner. A direct HID test confirmed idle mute, lock preservation, and restoration on a non-idle frame.
- macOS app 0.3.1 supports English and Hebrew. The floating panel was tested in another app's full-screen Space.

The development machine's flash logs and device-specific backup files remain private.
