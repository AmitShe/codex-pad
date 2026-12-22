#!/usr/bin/env python3
"""Control RGB on the documented Tastierino macropad (protocol 7)."""

import argparse
import json
import sys
import time

import hid


VID = 0x1189
PID = 0x8890
USAGE_PAGE = 0xFF60
REPORT_SIZE = 32

SET_RGB = 0x01
SAVE_CONFIG = 0x04
GET_LIGHTING = 0x08
SET_PULSE = 0x09
SET_AUTO_OFF = 0x0C
SET_RGB_LED = 0x0D
SET_BRIGHTNESS_LED = 0x0E
SET_CONTINUOUS_PULSE_LED = 0x10
GET_VERSION = 0x11


def parse_rgb(text):
    value = text.removeprefix("#")
    if len(value) != 6 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise argparse.ArgumentTypeError("Use a six-digit hex color, such as FF8000")
    return list(bytes.fromhex(value))


def parse_brightness(text):
    value = int(text)
    if not 0 <= value <= 255:
        raise argparse.ArgumentTypeError("Brightness must be between 0 and 255")
    return value


def open_macropad():
    devices = [
        info for info in hid.enumerate(VID, PID)
        if info.get("usage_page") == USAGE_PAGE
        and info.get("product_string") == "CH552 RGB MacroPad"
    ]
    if len(devices) != 1:
        raise RuntimeError(f"Expected one Tastierino RGB interface; found {len(devices)}")
    device = hid.device()
    device.open_path(devices[0]["path"])
    return device


def exchange(device, command, payload=b"", timeout=2):
    data = bytes([command]) + bytes(payload)
    if len(data) > REPORT_SIZE:
        raise ValueError("HID payload exceeds the report size")
    report = b"\0" + data.ljust(REPORT_SIZE, b"\0")
    if device.write(report) <= 0:
        raise RuntimeError("HID write failed")

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = bytes(device.get_feature_report(0, REPORT_SIZE + 1))
        if len(response) == REPORT_SIZE + 1 and response[0] == 0:
            response = response[1:]
        if len(response) == REPORT_SIZE and response[0] == (command | 0x80):
            if response[1] != 0:
                raise RuntimeError(f"Firmware rejected command 0x{command:02X}: {response[1]}")
            return response
        time.sleep(0.02)
    raise RuntimeError(f"No matching response to command 0x{command:02X}")


def get_version(device):
    return ".".join(str(part) for part in exchange(device, GET_VERSION)[2:5])


def get_lighting(device):
    response = exchange(device, GET_LIGHTING)
    return {
        "brightness": list(response[2:5]),
        "colors": [list(response[start:start + 3]) for start in (5, 8, 11)],
        "press_pulse_mask": response[14] & 7,
        "auto_off": bool(response[15] & 1),
        "continuous_pulse_mask": response[17] & 7,
        "continuous_pulse_period_ms": [
            int.from_bytes(response[start:start + 2], "little") for start in (18, 20, 22)
        ],
        "continuous_pulse_divisor": list(response[24:27]),
    }


def set_static_mode(device):
    lighting = get_lighting(device)
    exchange(device, SET_PULSE, bytes([0]))
    if lighting["auto_off"]:
        exchange(device, SET_AUTO_OFF, bytes([0, 9]))
    for led in range(3):
        if lighting["continuous_pulse_mask"] & (1 << led):
            period = lighting["continuous_pulse_period_ms"][led]
            divisor = lighting["continuous_pulse_divisor"][led]
            if not 500 <= period <= 3000 or not 2 <= divisor <= 255:
                raise RuntimeError("Firmware returned an invalid continuous-pulse setting")
            payload = bytes([led, 0]) + period.to_bytes(2, "little") + bytes([divisor])
            exchange(device, SET_CONTINUOUS_PULSE_LED, payload)


def verify_lighting(device, predicate):
    # Apply operations may take several firmware ticks to become visible in GET_LIGHTING.
    for _ in range(10):
        time.sleep(0.1)
        lighting = get_lighting(device)
        if predicate(lighting):
            return lighting
    raise RuntimeError(f"Lighting readback did not match the requested settings: {lighting}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="Read firmware and LED settings")

    rgb = commands.add_parser("rgb", help="Set three fixed colors and disable lighting effects")
    rgb.add_argument("colors", nargs=3, type=parse_rgb, metavar="RRGGBB")
    rgb.add_argument("--save", action="store_true", help="Persist the configuration in DataFlash")

    led = commands.add_parser("led", help="Change just one LED color")
    led.add_argument("index", type=int, choices=(1, 2, 3), metavar="1-3")
    led.add_argument("color", type=parse_rgb, metavar="RRGGBB")
    led.add_argument("--save", action="store_true")

    brightness = commands.add_parser("brightness", help="Change just one LED brightness")
    brightness.add_argument("index", type=int, choices=(1, 2, 3), metavar="1-3")
    brightness.add_argument("value", type=parse_brightness, metavar="0-255")
    brightness.add_argument("--save", action="store_true")

    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("This utility implements the macOS feature-report transport")

    device = open_macropad()
    try:
        version = get_version(device)
        if version not in ("1.0.1", "1.1.0", "1.1.1", "1.1.2"):
            raise RuntimeError(f"Expected compatible Tastierino or Codex Pad firmware, found {version}")

        if args.command == "status":
            lighting = get_lighting(device)
        elif args.command == "rgb":
            set_static_mode(device)
            exchange(device, SET_RGB, bytes(channel for color in args.colors for channel in color))
            lighting = verify_lighting(device, lambda state: (
                state["colors"] == args.colors
                and state["press_pulse_mask"] == 0
                and state["continuous_pulse_mask"] == 0
                and not state["auto_off"]
            ))
        elif args.command == "led":
            led_index = args.index - 1
            expected_colors = get_lighting(device)["colors"]
            expected_colors[led_index] = args.color
            exchange(device, SET_RGB_LED, bytes([led_index] + args.color))
            lighting = verify_lighting(device, lambda state: state["colors"] == expected_colors)
        else:
            led_index = args.index - 1
            expected_brightness = get_lighting(device)["brightness"]
            expected_brightness[led_index] = args.value
            exchange(device, SET_BRIGHTNESS_LED, bytes([led_index, args.value]))
            lighting = verify_lighting(device, lambda state: state["brightness"] == expected_brightness)

        if getattr(args, "save", False):
            exchange(device, SAVE_CONFIG)
        print(json.dumps({"firmware": version, **lighting}, indent=2))
    finally:
        device.close()


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)
