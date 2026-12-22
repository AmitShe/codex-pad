"""Persistent local UI language and physical keyboard orientation."""
import json
import os
from pathlib import Path
import tempfile
import threading

RUNTIME = Path.home() / 'Library/Application Support/CodexPad'
SETTINGS_FILE = RUNTIME / 'settings.json'
DEFAULTS = {'orientation': 'left', 'language': 'he'}
OPTIONS = {'orientation': ('left', 'right'), 'language': ('he', 'en')}


def read_settings(path=SETTINGS_FILE):
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    return {name: data.get(name) if data.get(name) in values else DEFAULTS[name]
            for name, values in OPTIONS.items()}


class Preferences:
    def __init__(self, path=SETTINGS_FILE):
        self.path = path
        self.lock = threading.Lock()
        self.value = read_settings(path)

    def snapshot(self):
        with self.lock:
            return dict(self.value)

    def update(self, changes):
        if not isinstance(changes, dict) or not changes:
            raise ValueError('Invalid preferences')
        for name, value in changes.items():
            if name not in OPTIONS or value not in OPTIONS[name]:
                raise ValueError('Invalid preference')
        with self.lock:
            updated = dict(self.value, **changes)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(prefix='settings.', dir=self.path.parent)
            try:
                with os.fdopen(fd, 'w') as handle:
                    json.dump(updated, handle, indent=2)
                os.replace(temporary, self.path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
            self.value = updated
            return dict(updated)


def device_order(sequence, orientation):
    """Translate left-to-right display order to the device's fixed PCB order."""
    return list(reversed(sequence)) if orientation == 'left' else list(sequence)


def display_index(device_index, orientation):
    """Translate a physical HID key index into the displayed choice position."""
    return 2 - device_index if orientation == 'left' else device_index
