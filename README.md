<p align="center"><img src="docs/images/codex-pad-icon.png" alt="Codex Pad app icon: a dial and three illuminated buttons" width="144"></p>

# Codex Pad

**A three-key RGB hardware controller for Codex on macOS.**

An inexpensive USB macropad from AliExpress becomes a physical status display and input device for Codex. Watch all local Codex sessions, answer questions from the three illuminated keys, and adjust brightness or lock the pad with its rotary encoder.

**Current versions:** macOS app **0.3.0** · dedicated firmware **1.1.1** · HID protocol **8**

## What it does

| Codex state | Hardware indication |
| --- | --- |
| Idle | Green light travels across the three keys |
| Working | Random RGB colors and independent brightness |
| Question | A fixed color for each available answer |
| Unread completion | All three LEDs pulse green |
| Unread error | All three LEDs pulse red |
| Codex unavailable | Dim white |

- **Ask and choose:** a compact floating question window displays the question, answer colors and matching physical keys. Actual action approvals use a one-time approval, defer-to-Codex, and deny choice. Persistent choices require a long press or a second confirmation.
- **Multi-session:** monitors local Codex conversations together, with unanswered questions taking priority.
- **Dial:** turn to adjust brightness. Press to lock or unlock all three physical keys.
- **macOS interface:** Hebrew and English, configurable left/right dial orientation, multi-monitor and full-screen question presentation, and an application icon.
- **Local operation:** the device uses a dedicated vendor HID interface, and the controller communicates over authenticated loopback. The app requires neither global keyboard monitoring nor Accessibility permission.

## Build your own

[**Step-by-step installation and firmware flashing guide →**](docs/installation.md)

You will need a compatible three-key/one-knob CH552G board, a Mac with Xcode Command Line Tools, a USB-A-to-C data cable or hub if direct USB-C fails, SDCC, and WCHISP. Check the chip and pinout on your own device before flashing. The original firmware on the tested keyboard was read-protected; the first firmware replacement may prevent factory rollback.

The guide includes building the firmware from the exact upstream commit, backing up the keyboard, flashing, building and installing the macOS app, connecting Codex, and recovery. The application and firmware extension can be built from this repository. The upstream Tastierino dependency is retrieved at build time.

## Hardware

| Component | Verified board |
| --- | --- |
| Controller | WCH CH552G, SOP-16, chip ID `0x5211` |
| USB VID/PID | `1189:8890` |
| Flash / DataFlash | 14 KiB / 128 bytes |
| Bootloader | 2.50, P1.5 entry on this board |
| LEDs | Three independently addressable RGB LEDs beside the switches |
| Controls | Three hot-swappable mechanical keys, clickable rotary encoder |

<img src="docs/images/pcb-front.jpg" alt="PCB front showing three RGB LEDs and switch sockets" width="420">

The tested device was sold as a [three-key RGB programmable macropad](https://www.aliexpress.com/item/1005007956595041.html). Similar-looking boards may have different controllers or pin mappings.

## Architecture

```mermaid
flowchart LR
    C[Codex Desktop sessions] --> O[Local session observer]
    Q[Codex question MCP tool] --> S[Local controller]
    H[PermissionRequest hook] --> S
    O --> S
    S <--> U[Native macOS app and floating panel]
    S <-->|USB Raw HID| F[CH552G firmware 1.1.1]
    F --> L[Three RGB LEDs]
    K[Keys and dial] --> F
```

The firmware samples the keys and rotary encoder, exposes release counters and hold times, and displays complete RGB frames. The local controller generates animations, prioritizes active requests, and associates each selection with its request ID. The native shell uses AppKit and WebKit to present the dashboard and question panel.

## Project documentation

- [Installation, verification and recovery](docs/installation.md)
- [Hardware investigation and original flashing procedure](docs/hardware-and-flashing.md)
- [Application architecture, behavior and version history](codex-pad/README.md)
- [Dedicated HID protocol and development notes](docs/firmware-protocol.md)
- [Project journal in Hebrew](docs/project-journal-he.md)

The open Codex Desktop application is required for observing local sessions. The session observer relies on local SQLite schemas that may change between Codex releases. The explicit MCP and permission hook support actionable questions. Other observed questions can be opened in their original Codex session.

## License and credits

The original Codex Pad code and documentation are available under the [MIT License](LICENSE). The firmware build depends on [Tastierino at commit c144526](https://github.com/iamvaleriofantozzi/Tastierino/tree/c14452609c5fd81f97be864398992ab433961177). This repository contains the original extension and build procedure. Because the pinned upstream repository has no explicit redistribution license, the combined firmware binary and upstream source are built locally by the reader. See [third-party notices](THIRD_PARTY.md) for credits and dependencies.
