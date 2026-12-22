#!/usr/bin/env python3
"""Back up and flash a selected CH552G macropad using WCHISP."""
import argparse
import datetime
import hashlib
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
IMAGE = ROOT / 'local-tooling/codex-pad-firmware/3keys_1knob.bin'
LOCAL_WCHISP = ROOT / 'local-tooling/wchisp/wchisp'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sha256', help='Expected firmware SHA-256')
    parser.add_argument('--image', type=Path, default=IMAGE)
    parser.add_argument('--wchisp', default=str(LOCAL_WCHISP) if LOCAL_WCHISP.is_file() else 'wchisp')
    parser.add_argument('--backup-dir', type=Path,
                        help='New directory for private backup files (default: timestamped directory)')
    parser.add_argument('--expected-uid', help='Optionally require a previously recorded chip UID')
    parser.add_argument('--from-version', choices=['1.0.1', '1.1.0', '1.1.1', '1.1.2'],
                        help='Enter ISP from an existing compatible firmware; otherwise connect in ISP first')
    parser.add_argument('--to-version', default='1.1.2', choices=['1.1.0', '1.1.1', '1.1.2'])
    args = parser.parse_args()
    image = args.image.resolve()
    if hashlib.sha256(image.read_bytes()).hexdigest() != args.sha256.lower() or not 0 < image.stat().st_size <= 0x3800:
        raise RuntimeError('Firmware checksum or size mismatch')
    if not shutil.which(args.wchisp):
        raise RuntimeError('WCHISP is missing. Install wchisp or pass --wchisp /path/to/wchisp.')

    def isp(*command):
        result = subprocess.run([args.wchisp, '--usb', *command], capture_output=True,
                                text=True, timeout=35)
        report = result.stdout + result.stderr
        if result.returncode:
            raise RuntimeError(f'wchisp {command[0]} failed: {report}')
        return report

    if args.from_version:
        # Existing replacement firmware offers a Raw HID bootloader command.
        sys.path.insert(0, str(ROOT / 'tools'))
        sys.path.append(str(ROOT / 'local-tooling/python-packages'))
        from macropad import open_macropad, get_version, exchange
        device = open_macropad()
        try:
            if get_version(device) != args.from_version:
                raise RuntimeError(f'Expected firmware {args.from_version}')
        finally:
            device.close()
        # Reopen the interface for the reboot request as the upstream client
        # does. A resetting HID interface can lose the response.
        device = open_macropad()
        try:
            try:
                exchange(device, 0x06, timeout=.3)
            except (RuntimeError, OSError):
                pass
        finally:
            device.close()

    def single_chip():
        probe = isp('probe')
        if 'Found 1 USB device' not in probe or 'CH552' not in probe:
            raise RuntimeError('Expected exactly one CH552 in USB ISP mode')
        info = isp('info', '--chip', 'CH552')
        match = re.search(r'Chip UID:\s*([0-9A-Fa-f-]+)', info)
        if not match or 'CH552[0x5211]' not in info:
            raise RuntimeError('Unexpected bootloader identity')
        return match.group(1).upper(), info

    for attempt in range(30):
        try:
            uid, info = single_chip()
            break
        except RuntimeError:
            if attempt == 29:
                raise
            time.sleep(.15)
    expected_uid = args.expected_uid
    archived_identity = ROOT / 'original-backup/bootloader-info.txt'
    if expected_uid is None and archived_identity.is_file():
        match = re.search(r'Chip UID:\s*([0-9A-Fa-f-]+)', archived_identity.read_text())
        if match:
            expected_uid = match.group(1)
    if expected_uid and uid != expected_uid.upper():
        raise RuntimeError('Bootloader identity mismatch. No firmware written.')
    print('CH552 bootloader identity verified', flush=True)

    timestamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    archive = args.backup_dir or ROOT / 'firmware-installed' / timestamp
    archive.mkdir(parents=True, exist_ok=False)
    (archive / 'bootloader-info.txt').write_text(info)
    backup = archive / 'dataflash.bin'
    second = archive / 'dataflash-verification.bin'
    isp('eeprom', 'dump', str(backup))
    isp('eeprom', 'dump', str(second))
    if backup.stat().st_size != 128 or backup.read_bytes() != second.read_bytes():
        raise RuntimeError('Configuration backup did not verify. No firmware written.')
    print(f'DataFlash backed up twice in {archive}; both 128-byte reads match', flush=True)
    if single_chip()[0] != uid:
        raise RuntimeError('Bootloader identity changed. No firmware written.')

    installed = archive / f'codex-pad-v{args.to_version}.bin'
    shutil.copyfile(image, installed)
    if hashlib.sha256(installed.read_bytes()).hexdigest() != args.sha256.lower():
        raise RuntimeError('Copied firmware failed verification')
    with (archive / 'flash-log.txt').open('w') as log:
        child = subprocess.Popen([args.wchisp, '--usb', 'flash', str(installed)],
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        verified = False
        for line in child.stdout:
            verified = verified or 'Verify OK' in line
            log.write(line)
            log.flush()
            if 'Verify' in line or 'written' in line or 'ERROR' in line:
                print(line, end='', flush=True)
        code = child.wait()
        log.write(f'Exit code: {code}\n')
    if code != 0 or not verified:
        raise RuntimeError(f'Firmware flashing or verification failed; see {archive / "flash-log.txt"}')
    print('Dedicated firmware written and verified', flush=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
