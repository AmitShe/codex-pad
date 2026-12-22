# Install and build Codex Pad

This guide covers a new installation from a clean checkout. The tested setup used an Apple silicon Mac, firmware 1.1.2, WCHISP 0.3.0, SDCC 4.6.0, macOS's Python 3.9.6, and the Codex desktop app.

## 1. Requirements and checkout

- A CH552G SOP-16 three-key, one-encoder macropad with matching wiring. See the [hardware photos, pinout and measurements](hardware-and-flashing.md).
- macOS, Git, Xcode Command Line Tools, and the Codex desktop app. For global integration, the Codex CLI must also be available on your shell PATH.
- SDCC with the MCS-51 compiler and tools `packihx` and `sdobjcopy`.
- [WCHISP v0.3.0](https://github.com/ch32-rs/wchisp/releases/tag/v0.3.0) for your architecture. Put the executable on PATH or pass its path to the flash script.
- A USB data cable. On this board, USB-A-to-C through a hub reliably enumerated while direct C-to-C failed.
- A multimeter and suitable insulated probe or clip for first-time bootloader entry on stock hardware.

Install the Xcode Command Line Tools if needed:

```sh
xcode-select --install
```

For example, with a working Homebrew installation, SDCC can be installed with `brew install sdcc`. Check that your tools are available:

```sh
sdcc --version
wchisp --help
/usr/bin/python3 --version
/usr/bin/python3 -m pip --version
codex --version
```

Clone this project:

```sh
git clone https://github.com/AmitShe/codex-pad.git
cd codex-pad
```

All subsequent commands assume the repository root. Generated files and private backups are created inside ignored directories.

## 2. Build the dedicated firmware

The firmware extension is built against the exact Tastierino source revision used on the tested device. First retrieve and pin that source:

```sh
mkdir -p local-tooling
git clone https://github.com/iamvaleriofantozzi/Tastierino.git local-tooling/tastierino-source
git -C local-tooling/tastierino-source checkout --detach c14452609c5fd81f97be864398992ab433961177
python3 codex-pad/firmware/build.py
```

The script validates the supplied stock replacement image, copies the pinned source into a build directory, applies the Codex Pad modifications, compiles with SDCC and checks the 14 KiB flash limit.

Generated image: `local-tooling/codex-pad-firmware/3keys_1knob.bin`

With the tested SDCC 4.6.0 toolchain, the image has **13,331 bytes** and SHA-256:

```text
1af1d9314dfb32ad9858511b501867a3482790b1619f1288e9333133f90e81de
```

A clean rebuild from the upstream Git checkout reproduced this hash exactly. Verify the generated image with `shasum -a 256 -c codex-pad/firmware/SHA256SUMS`. A different compiler version may generate a different image; use the tested compiler when reproducing the verified firmware. If using an installed compiler outside PATH, pass `--sdcc-bin /path/to/bin`. The `--upstream` and `--output` options support alternative checkout and build directories.

## 3. Back up your keyboard and enter USB ISP

**First-time flashing erases the application flash.** The stock application on the tested controller was read-protected, and no matching factory recovery image was found. A 128-byte DataFlash backup preserves settings; it cannot recreate the application. Proceed only if you accept that recovery limitation.

Quit Codex Pad and Tastierino Control Center before accessing the hardware independently. Disconnect other WCH ISP devices. Confirm the board and chip marking.

### Stock firmware

On the tested board, hardware entry worked by holding **P1.5 (SOP-16 pin 3) at verified GND** during power-on. Pin 14 is GND. With USB disconnected, use the multimeter continuity/resistance mode to identify a ground point, verify the pin-1 orientation and avoid the neighboring supply pins. The USB connector shield did not have continuity to GND on the tested board.

1. Disconnect USB.
2. Temporarily connect pin 3 to the verified ground point.
3. Attach the USB data cable while holding the connection. Remove the temporary ground connection once the bootloader is entered.
4. Immediately check USB ISP detection:

```sh
wchisp --usb probe
wchisp --usb info --chip CH552
```

Expect exactly one CH552 with chip ID `0x5211`. Bootloader entry wiring varies by controller/board configuration. If detection fails, consult the [full hardware investigation](hardware-and-flashing.md#4-determine-the-bootloader-entry-method). Avoid guessing pins or connecting supply rails.

### Existing Tastierino or Codex Pad firmware

With the compatible firmware already installed, enter ISP by holding physical key 1 during USB power-on, or use the software command supported by the flash helper. Consult the upstream [recovery procedure](https://github.com/iamvaleriofantozzi/Tastierino/tree/c14452609c5fd81f97be864398992ab433961177).

## 4. Flash and verify

Once the keyboard is in USB ISP mode, run the following using the verified image from step 2:

```sh
python3 codex-pad/firmware/flash.py 1af1d9314dfb32ad9858511b501867a3482790b1619f1288e9333133f90e81de
```

The helper checks the image hash and size, matches exactly one CH552 bootloader, saves its identity, reads the 128-byte DataFlash twice and compares the copies, verifies the same chip remains selected, then flashes with WCHISP's write and verification operation. It prints the location of the timestamped private backup under `firmware-installed/`. Keep that directory.

For an existing 1.0.1 installation, you can instead enter the bootloader from software:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
python codex-pad/firmware/flash.py 1af1d9314dfb32ad9858511b501867a3482790b1619f1288e9333133f90e81de --from-version 1.0.1
```

Use `--from-version 1.1.0`, `1.1.1` or `1.1.2` for other existing compatible firmwares. Quit Codex Pad before attempting software bootloader entry. Supply `--wchisp /path/to/wchisp` if needed. The `--expected-uid` option can bind the flash operation to a recorded chip identity.

Leave the USB cable connected until WCHISP reports **Verify OK**. Reconnect the keyboard if necessary. It should enumerate as `CH552 RGB MacroPad`, VID/PID `1189:8890`.

Optional independent checks with the app closed:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r tools/requirements.txt
python tools/macropad.py status
python tools/macropad.py rgb FF0000 00FF00 0000FF
```

The status should report firmware 1.1.2. All three RGB LEDs should show distinct colors. The standalone RGB tool writes only RAM by default; `--save` persists settings. Quit the utility before opening Codex Pad.

## 5. Build and install the app

```sh
codex-pad/app/build.sh
codex-pad/update-app.sh
```

The build uses Xcode's Swift compiler and `/usr/bin/python3`, installs the pinned HID dependency into the app's own bundle and generates the icon. The signed local application is built under `local-tooling/CodexPad.app` and copied to `/Applications/Codex Pad.app`. The update script checks for pending actionable questions before replacing a running installation.

Open **Codex Pad** from Applications if it is not open already. The dashboard should report Keyboard connected. Confirm that the displayed orientation matches your physical pad and use the Language selector for English or Hebrew. When the dashboard displays Ready, press the dial to suppress the green animation until the next Codex state change. Press again to restore the idle animation immediately. The app uses ad-hoc local signing; the build from source is intended to be run on your own Mac.

## 6. Connect Codex

The dashboard automatically reads local Codex Desktop session status while the app is open. To enable questions that can be answered directly using the pad, register the local MCP server:

```sh
codex mcp add codex-pad -- /usr/bin/python3 '/Applications/Codex Pad.app/Contents/Resources/bridge.py'
codex mcp list
```

Optional global integration for permission popups and ordinary question routing:

```sh
python3 codex-pad/install_integration.py
```

Read the new entry in Codex **Settings → Hooks** and approve/trust the permission hook if you want to forward genuine permission requests to the pad. The installer preserves existing hook and agent settings. The tool's global guidance asks Codex to prefer the local question tool for genuine user decisions.

If you want the local question display to open without a redundant preliminary approval, review the registered MCP server and run:

```sh
python3 codex-pad/configure_question_approval.py
```

This opt-in applies only to `codex-pad.ask`. The actual answer and action-specific approvals require an explicit selection. No broad permissions are added.

Restart Codex or start a new conversation if its MCP discovery is cached. Ask Codex to present a harmless three-option test using `codex-pad.ask`. Confirm that each color and physical key corresponds to its on-screen option.

## 7. Troubleshooting and recovery

| Symptom | Check |
| --- | --- |
| Keyboard absent | Try a known USB data cable, USB-A-to-C through a hub, and check `hidutil list --matching '{"VendorID":4489,"ProductID":34960}'`. |
| HID interface busy | Quit Tastierino Control Center or any independent HID script. |
| No Codex session information | Open the Codex desktop app. The local database adapter may need revision for a newer desktop version. |
| Question opens in main Codex window | Confirm the MCP server is discovered. Verify and trust the hook if forwarding permissions. Some native questions can only be answered in Codex. |
| Floating window on wrong display | Select **Question Display** in the app menu and choose Automatic or a fixed screen. |
| Colors or choices reversed | Use **Keyboard orientation** to match the side of the physical dial. |
| Keys inactive | Press the dial during a question to toggle the key lock. A compact amber lock indicator next to the question heading indicates when the keys are locked. Keys select answers only when a supported question is active. |
| Build hash differs | Check the pinned upstream commit and compiler version. Rebuild with SDCC 4.6.0 to reproduce the tested image. |

If a firmware upgrade fails, re-enter ISP using the hardware method and flash a previously verified compatible image. The original Tastierino 1.0.1 image can be obtained from the pinned dependency checkout. Factory rollback requires a matching original application image in addition to the saved DataFlash.

Uninstall the Codex integration with `codex mcp remove codex-pad`, remove the Codex Pad entry under `PermissionRequest` in `~/.codex/hooks.json`, and remove the Codex Pad question-routing section from `~/.codex/AGENTS.md` if added. Remove the corresponding per-tool section in `~/.codex/config.toml` if it remains. Quit the app and remove it from Applications. Preferences are stored locally under `~/Library/Application Support/CodexPad/`.

## Development checks

```sh
python3 -m unittest discover -s codex-pad/tests -v
cc -std=c99 -Wall -Wextra -Werror codex-pad/tests/test_encoder.c -o /tmp/codex-pad-encoder-test
/tmp/codex-pad-encoder-test
codex-pad/app/build.sh
python3 codex-pad/firmware/build.py
```

The [firmware protocol reference](firmware-protocol.md) describes the two dedicated HID commands.
