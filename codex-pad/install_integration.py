#!/usr/bin/env python3
"""Merge the optional Codex Pad hook and question guidance into user settings."""
import json
import os
from pathlib import Path
import shlex
import stat
import tempfile

ROOT = Path.home() / '.codex'
BRIDGE = Path('/Applications/Codex Pad.app/Contents/Resources/bridge.py')
MARKER = '## Codex Pad question routing'
GUIDANCE = '''## Codex Pad question routing

When a task genuinely requires the user's decision or clarification and the `codex-pad` MCP question tool is available, prefer its `ask` tool. Use the actual project/task name as the title, write the full question, and provide concise answers in the original intended order. Mark choices as `approve`, `deny`, `persistent`, or `neutral` where appropriate. Use `allow_text` for a free-form answer. Treat only the returned selection as the user's answer. If the tool is unavailable, expires, or returns an error, use the normal Codex question flow. Continue using Codex's configured approval and sandbox mechanisms for permission requests. Do not send secrets or credentials through this tool.
'''


def save(path, original, updated):
    """Atomically preserve existing settings and make a local recovery copy."""
    if original == updated:
        return
    if path.is_symlink():
        raise RuntimeError(f'{path} is a symlink; merge the settings at its destination manually.')
    mode = stat.S_IMODE(path.stat().st_mode) if original is not None else 0o600
    fd, name = tempfile.mkstemp(prefix=path.name + '.codex-pad.', dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, 'w') as handle:
            os.fchmod(handle.fileno(), mode)
            handle.write(updated)
        current = path.read_text() if path.exists() else None
        if current != original:
            raise RuntimeError(f'{path} changed while installing. Retry to use the current settings.')
        if original is not None:
            fd, backup_name = tempfile.mkstemp(prefix=path.name + '.before-codex-pad.', dir=path.parent)
            with os.fdopen(fd, 'w') as backup:
                backup.write(original)
            print(f'Previous settings backed up at {backup_name}')
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def main():
    if not BRIDGE.is_file():
        raise SystemExit('Install Codex Pad.app first')
    ROOT.mkdir(exist_ok=True)
    command = shlex.join(['/usr/bin/python3', str(BRIDGE), '--permission-hook'])
    entry = {'hooks': [{'type': 'command', 'command': command, 'timeout': 210,
                        'statusMessage': 'Waiting for Codex Pad'}]}
    hooks = ROOT / 'hooks.json'
    original = hooks.read_text() if hooks.exists() else None
    existing = json.loads(original) if original is not None else {'hooks': {}}
    entries = existing.setdefault('hooks', {}).setdefault('PermissionRequest', [])
    if not any(h.get('command') == command for group in entries for h in group.get('hooks', [])):
        entries.append(entry)
        save(hooks, original, json.dumps(existing, indent=2) + '\n')
    print('PermissionRequest hook configured; review its trust in Codex Settings > Hooks.')

    instructions = ROOT / 'AGENTS.md'
    original = instructions.read_text() if instructions.exists() else None
    if not original or MARKER not in original:
        updated = (original.rstrip() + '\n\n' if original else '') + GUIDANCE
        save(instructions, original, updated)
    print('Global question-routing guidance configured.')


if __name__ == '__main__':
    main()
