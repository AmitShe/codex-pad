#!/usr/bin/env python3
"""Apply the user's explicit, tool-scoped approval for displaying local questions."""
import os
from pathlib import Path
import re
import stat
import tempfile

config = Path.home() / '.codex/config.toml'
original = config.read_text()
if not re.search(r'(?m)^\[mcp_servers\.(?:codex-pad|"codex-pad")\]\s*$', original):
    raise SystemExit('The installed Codex Pad MCP server is missing.')

header = '[mcp_servers.codex-pad.tools.ask]'
if re.search(r'(?m)^\[mcp_servers\.(?:codex-pad|"codex-pad")\.tools\.(?:ask|"ask")\]\s*$', original):
    raise SystemExit('An existing per-tool approval section needs review; no config was changed.')

updated = original.rstrip() + '\n\n' + header + '\napproval_mode = "approve"\n'
mode = stat.S_IMODE(config.stat().st_mode)
fd, name = tempfile.mkstemp(prefix='config.codex-pad.', dir=config.parent)
temporary = Path(name)
try:
    os.fchmod(fd, mode)
    with os.fdopen(fd, 'w') as handle:
        handle.write(updated)
    if config.read_text() != original:
        raise RuntimeError('Codex configuration changed while updating. Retry without overwriting.')
    os.replace(temporary, config)
finally:
    if temporary.exists():
        temporary.unlink()
print('Configured approval for codex-pad.ask only.')
