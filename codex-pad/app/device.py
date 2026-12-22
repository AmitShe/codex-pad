"""CH552 private Raw HID transport. Never watches the system keyboard."""
import time
import socket

import hid


class Pad:
    def __init__(self):
        self.device = None
        self.nonce = 0
        self.version = ''
        self.dedicated = False

    def connect(self):
        # Avoid two independent Raw HID clients writing the same feature reports.
        try:
            probe = socket.create_connection(('127.0.0.1', 8765), timeout=0.15)
        except OSError:
            pass
        else:
            probe.close()
            raise RuntimeError('Close Tastierino Control Center to use the pad in Codex Pad.')
        matches = [x for x in hid.enumerate(0x1189, 0x8890) if x.get('usage_page') == 0xff60 and x.get('product_string') == 'CH552 RGB MacroPad']
        if len(matches) != 1:
            raise RuntimeError(f'Expected one external pad, found {len(matches)}')
        self.device = hid.device()
        self.device.open_path(matches[0]['path'])
        self.version = '.'.join(map(str, self.exchange(0x11)[2:5]))
        self.dedicated = self.version in ('1.1.0', '1.1.1', '1.1.2')
        if self.version not in ('1.0.1', '1.1.0', '1.1.1', '1.1.2'):
            raise RuntimeError(f'Unsupported firmware {self.version}')
        self.exchange(0x09, bytes([0]))
        self.exchange(0x0c, bytes([0, 9]))
        for led in range(3):
            self.exchange(0x10, bytes([led, 0, 244, 1, 20]))

    def close(self):
        if self.device:
            self.device.close()
            self.device = None

    def exchange(self, code, payload=b'', echo_offset=None):
        data = bytes([code])+bytes(payload)
        if self.device.write(b'\0'+data.ljust(32, b'\0')) <= 0:
            raise RuntimeError('HID write failed')
        deadline = time.monotonic()+0.65
        while time.monotonic() < deadline:
            packet = bytes(self.device.get_feature_report(0,33))
            if len(packet)==33 and packet[0]==0:
                packet=packet[1:]
            if len(packet)==32 and packet[0]==(code|0x80) and (echo_offset is None or packet[echo_offset]==payload[0]):
                if packet[1]:
                    raise RuntimeError(f'Firmware rejected {code:#x}')
                return packet
            time.sleep(.012)
        raise RuntimeError(f'Timeout communicating with pad ({code:#x})')

    def next_nonce(self):
        self.nonce = (self.nonce+1) % 256
        return self.nonce

    def controls(self):
        if not self.dedicated:
            return None
        r = self.exchange(0x12,bytes([self.next_nonce()]),echo_offset=14)
        return {'pressed':r[2]&7,'locked':bool(r[3]),'master':r[4], 'idle_muted': self.version == '1.1.2' and bool(r[15]), 'releases':list(r[5:8]),'held_ms':[int.from_bytes(r[i:i+2],'little')*5 for i in (8,10,12)]}

    def frame(self, colors, levels, idle=False):
        values = bytes(x for color in colors for x in color)
        if self.dedicated:
            self.exchange(0x13,bytes([self.next_nonce()])+values+bytes(levels)+bytes([int(idle and self.version == "1.1.2")]),echo_offset=2)
        else:
            self.exchange(0x01,values)
            self.exchange(0x05,bytes(levels))
