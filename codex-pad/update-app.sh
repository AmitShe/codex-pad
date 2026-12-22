#!/bin/zsh
# Replace the local app without interrupting a pending Codex Pad request.
set -eu
cd "${0:A:h}"
app_dest='/Applications/Codex Pad.app'
app_src="${PWD:h}/local-tooling/CodexPad.app"
/usr/bin/codesign --verify --deep --strict "$app_src"
pid=$(/usr/sbin/lsof -nP -t -iTCP:8767 -sTCP:LISTEN || true)
if [[ -n "$pid" ]]; then
  child_command=$(/bin/ps -p "$pid" -o command=)
  [[ "$child_command" == *'/Applications/Codex Pad.app/Contents/Resources/server.py' ]]
  parent_pid=$(/bin/ps -p "$pid" -o ppid= | xargs)
  [[ "$(/bin/ps -p "$parent_pid" -o command=)" == '/Applications/Codex Pad.app/Contents/MacOS/CodexPad' ]]
  /usr/bin/python3 - <<'PY'
from pathlib import Path
import json
import time
import urllib.request

token = (Path.home()/'Library/Application Support/CodexPad/token').read_text().strip()
for attempt in range(20):
    request = urllib.request.Request('http://127.0.0.1:8767/api/state', headers={'X-Pad-Token': token})
    with urllib.request.urlopen(request, timeout=3) as response:
        state = json.load(response)
    if not state.get('question') and not state.get('queued'):
        break
    time.sleep(.3)
else:
    raise SystemExit('A question from another session is still pending. No application was stopped.')
PY
  /bin/kill -TERM "$parent_pid"
  for attempt in {1..24}; do
    if ! /usr/sbin/lsof -nP -iTCP:8767 -sTCP:LISTEN >/dev/null 2>&1; then break; fi
    sleep .25
  done
  if /usr/sbin/lsof -nP -iTCP:8767 -sTCP:LISTEN >/dev/null 2>&1; then
    echo 'Previous instance still active'
    exit 1
  fi
fi
/usr/bin/ditto "$app_src" "$app_dest"
/usr/bin/codesign --verify --deep --strict "$app_dest"
/usr/bin/open -a "$app_dest"
echo 'Updated Codex Pad application.'
