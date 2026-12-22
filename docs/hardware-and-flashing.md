# Hardware investigation and firmware upgrade

This is a record of the procedure verified on one three-key and one-knob CH552G macropad. Use the controller markings, USB IDs and actual continuity measurements when matching another board. Replacing the application requires erasing code flash. On this unit the original application was protected and could not be backed up.

## 1. Identify the USB device

The macOS diagnostics used throughout the project were:

```sh
ioreg -p IOUSB -w0
hidutil list --matching '{"VendorID":4489,"ProductID":34960}'
```

Initially no external USB device or HID keyboard appeared using a direct C-to-C connection. Changing to a USB-A-to-C cable attached to a USB hub produced the expected HID interfaces, with VID `0x1189`, PID `0x8890`. This behavior is consistent with the missing USB-C CC pull-down resistors reported on this family of inexpensive boards.

## 2. Explore the stock LED controls

The stock-device tool was [ch57x-keyboard-tool v1.7.0](https://github.com/kriomant/ch57x-keyboard-tool/releases/tag/v1.7.0). The downloaded macOS universal binary required `libusb` at runtime. On this Mac, a verified arm64 libusb 1.0.30 Homebrew bottle was unpacked into a temporary directory, allowing the tool to run with `DYLD_LIBRARY_PATH` set. No system-wide package manager installation was required.

```sh
ch57x-keyboard-tool --vendor-id 4489 --product-id 34960 led 1
ch57x-keyboard-tool --vendor-id 4489 --product-id 34960 led 2
ch57x-keyboard-tool --vendor-id 4489 --product-id 34960 led 3
```

| Stock command | Observation on this device |
| --- | --- |
| `led 1` | One light was visible near the left key during the initial test. |
| `led 2` | A multicolor animation moved across the three keys. |
| `led 3` | The LEDs went dark. |

The device was returned to mode 2. Its documented stock protocol provides a global LED effect. The new feature required a firmware with an independent RGB control interface.

<img src="images/stock-lighting.jpg" alt="Stock firmware showing the purple LED near one mechanical switch" width="600">

## 3. Inspect the hardware

The switch has two metal contacts and a transparent plastic housing. Its LED is soldered to the PCB beside the socket.

<img src="images/switch-and-socket.jpg" alt="Removed switch with two copper contacts and the empty keyboard socket" width="520">

With the USB cable disconnected, the four enclosure screws were removed and both sides of the PCB photographed.

| PCB front | PCB back |
| --- | --- |
| <img src="images/pcb-front.jpg" alt="PCB front with three LEDs" width="300"> | <img src="images/pcb-back.jpg" alt="PCB back with the USB connector, switch contacts and controller" width="300"> |

<img src="images/ch552g-closeup.jpg" alt="CH552G package with pin-1 dot and R12" width="600">

The close-up of the controller uses the same readable orientation as the measurements (dot at bottom left). Numbering follows the CH552G SOP-16 pinout in the [WCH datasheet](https://cdn-learn.adafruit.com/assets/assets/000/129/847/original/CH552DS1.PDF).

```text
          16   15   14   13   12   11   10    9
        ┌──────────────────────────────────────┐
        │             CH552G                   │
        │ ●                                    │
        └──────────────────────────────────────┘
           1    2    3    4    5    6    7    8
```

| Pin | Signal |
| --- | --- |
| 3 | P1.5, alternate boot input |
| 12 | P3.6 / UDP (USB D+) |
| 14 | GND |
| 15 | VCC |
| 16 | V33, internal 3.3 V regulator |

## 4. Determine the bootloader entry method

### R12 investigation

On this PCB, R12 is an empty two-pad footprint beside the controller. The documented pull-up method for similar boards involves temporarily bridging those pads before USB power-on. Repeated trials continued to enumerate the original keyboard as `1189:8890`.

The following measurements were made with power disconnected. In the close-up orientation, A is the upper pad of R12 and B the lower pad.

| Test points | Measured resistance |
| --- | --- |
| R12-A to pin 12 (D+) | Approximately 0 Ω |
| R12-B to pin 12 | No continuity |
| R12-A to pin 16 (V33) | No continuity |
| R12-B to pin 16 | Approximately 9.8 kΩ |
| Pin 12 to pin 16 with R12 bridged | Approximately 9.8 kΩ |

These measurements confirmed the installed pull-up circuit and the electrical continuity of the bridge. The subsequent chip configuration explained why that input did not select the bootloader.

### P1.5 entry (successful on this board)

[A documented investigation of a similar macropad](https://hackaday.io/project/172143/instructions/discussion-184675) describes selecting the bootloader by pulling P1.5 to ground when the D+ approach fails. This was the working route for this unit.

First, the following tests were made with USB disconnected:

- Pin 3 to pin 15 (VCC) had no continuity.
- Pin 3 to pin 16 (V33) had no continuity.
- The USB connector's metal shield did not have continuity to pin 14 on this PCB.
- A left-side metal contact of one switch socket measured approximately 0 Ω to pin 14. This was used as the verified GND point.

Using that confirmed ground contact, P1.5 was temporarily connected to ground before the USB cable was attached. The connection was held briefly at power-on and removed. A read-only bootloader monitor was already running to catch the brief USB ISP connection.

Keep the USB hub attached to the host so that the controller can enumerate promptly. Avoid touching neighboring pins, especially the supply pins. For a different PCB, verify the ground point and pin connections before using any hardware entry method.

The tool identified:

```text
Chip: CH552[0x5211] (Code Flash: 14KiB, Data EEPROM: 128 Bytes)
BTVER(bootloader ver): 02.50
DOWNLOAD_CFG 0x0 -> P1.5
CODE_PROTECT 0x0
```

## 5. Preserve the original state

The actual flasher and backup tool was [wchisp v0.3.0](https://github.com/ch32-rs/wchisp/releases/tag/v0.3.0), using its arm64 macOS release. These are the read-only operations used once the bootloader was visible:

```sh
wchisp --usb probe
wchisp --usb info --chip CH552
mkdir -p original-backup
wchisp --usb eeprom dump original-backup/stock-dataflash.bin
wchisp --usb eeprom dump original-backup/stock-dataflash-verification.bin
cmp original-backup/stock-dataflash.bin original-backup/stock-dataflash-verification.bin
shasum -a 256 original-backup/stock-dataflash.bin
```

Both actual reads were exactly 128 bytes and produced the same SHA-256 hash. The two raw DataFlash dumps, chip configuration, device identity, reading log and checksums were archived locally. The stock LED mode at the time of backup was 2 (rainbow chase).

The datasheet defines `CODE_PROTECT = 0` as read protection. Bootloader version 2.50 provides no supported application flash read command. An exhaustive search of the EnergyFort/SIKAI downloads and community firmware projects yielded configuration applications and replacement firmware, but no verified stock application image for this PCB. **A complete factory rollback therefore remains unavailable**. The DataFlash dump preserves the original settings and would be useful alongside a correct factory image if one becomes available.

References for recovery limits:

- [WCH CH552 datasheet](https://cdn-learn.adafruit.com/assets/assets/000/129/847/original/CH552DS1.PDF), §§6.2 and 6.6.
- [Independent CH552 preservation and recovery investigation](https://github.com/brookesdjb/macropad-configurator/blob/main/RECOVERY.md).
- [EnergyFort/SIKAI official software downloads](https://sikaicase.com/blogs/news/before-software-setting).

## 6. Install the replacement firmware

After saving the backup and receiving explicit agreement to proceed without a full factory recovery image, the following Tastierino build was selected:

| Field | Value |
| --- | --- |
| Upstream | [Tastierino firmware](https://github.com/iamvaleriofantozzi/Tastierino) |
| Source commit | `c14452609c5fd81f97be864398992ab433961177` |
| Upstream file | `firmware/3keys_1knob.bin` |
| Raw image size | 11,934 bytes |
| SHA-256 | `dcd97ab62747b00332ba945ddd55f731d41d5bdc70606378d1477392771a01e3` |
| Firmware version | 1.0.1 |
| HID protocol | 7 |

The binary's defined bytes were compared to the upstream Intel HEX file (`3keys_1knob.hex`) with zero mismatches. Its highest address was `0x2E9D`, within the `0x3800` application boundary.

For this specific hardware, the successful flash command was:

```sh
wchisp --usb flash firmware-installed/tastierino-c144526.bin
```

The actual automated workflow first identified the chip and checked its unique ID against the earlier backup. The firmware SHA-256 was also checked before enabling the flash step. Only the approved device entered the flash operation.

The flasher aligned the image to 12,288 bytes, erased 13 code-flash sectors, wrote the image, and returned:

```text
Code flash 12288 bytes written
Verifying...
Verify OK
Exit code: 0
```

Keep USB power attached through write and verification. After reset the device enumerated as `CH552 RGB MacroPad`, VID `1189`, PID `8890`, with a vendor HID usage page of `0xFF60` and a standard keyboard interface.

## 7. Verify independent RGB control

The firmware uses 32-byte Raw HID reports. The host-specific report-ID prefix and response handling are documented by the [upstream protocol](https://github.com/iamvaleriofantozzi/Tastierino/blob/c14452609c5fd81f97be864398992ab433961177/docs/05-protocollo-raw-hid.md). Relevant commands in the pinned version follow.

| Command | Value | Meaning |
| --- | --- | --- |
| SET_RGB | `0x01` | Set three RGB triplets |
| SAVE_CONFIG | `0x04` | Persist current settings |
| SET_BRIGHTNESS | `0x05` | Set brightness per LED |
| GET_LIGHTING | `0x08` | Read RGB, brightness and effect settings |
| SET_PULSE | `0x09` | Set press-pulse flags |
| SET_RGB_LED | `0x0D` | Update a single LED |
| SET_BRIGHTNESS_LED | `0x0E` | Update a single LED brightness |
| GET_VERSION | `0x11` | Read firmware version |

The existing upstream configurator code and `hidapi` 0.14.0.post4 were used to establish working control. The LED values were then set and persisted:

| Logical LED | RGB | Brightness |
| --- | --- | --- |
| 1 | `(255, 0, 0)` | 160 |
| 2 | `(0, 255, 0)` | 160 |
| 3 | `(0, 0, 255)` | 160 |

Press-pulse effects, continuous pulses and auto-off were disabled. Readback confirmed the expected values. The user observing the physical device confirmed that all three LEDs had distinct, steady colors.

The repository's standalone [control utility](../tools/macropad.py) is an independently implemented, narrowly scoped interface for repeating these RGB operations on macOS. It uses the tested protocol and filters on both the USB identity and vendor usage page. A subsequent device-connected `status` check returned firmware 1.0.1, the original three distinct colors at brightness 160 and all lighting effects disabled. This readback is preserved locally in `firmware-installed/lighting-state.json`.

## Local archive

The development machine retains `original-backup` (raw factory DataFlash, configuration and checksums), `firmware-installed` (the installed binary, its hash and flashing log), and `local-tooling` (the exact tools, archived scripts, source snapshot and original photos). Those directories are excluded from Git by default because they contain device-specific data and third-party binaries. The public-facing documents and controls reside outside those directories.
