#!/bin/zsh
set -eu
cd "${0:A:h}"
root="${PWD:h:h}"
bundle="$root/local-tooling/CodexPad.app"
res="$bundle/Contents/Resources"
mkdir -p "$bundle/Contents/MacOS" "$res/python-packages"
icon_build="$root/local-tooling/macos-app/build"
mkdir -p "$icon_build"
xcrun swiftc -swift-version 5 -framework AppKit -module-cache-path "$icon_build/module-cache" MakeIcon.swift -o "$icon_build/make-icon"
"$icon_build/make-icon" "$res/CodexPad.icns"
cp "$PWD"/{server,device,model,bridge,preferences}.py "$res/"
cp -R "$PWD/static" "$res/"
# Use the same interpreter as the application at runtime. A local dependency
# cache may be supplied for offline builds; otherwise install the pinned wheel.
python=/usr/bin/python3
cached_packages="${CODEX_PAD_HIDAPI_DIR:-$root/local-tooling/python-packages}"
if PYTHONPATH="$cached_packages" "$python" -c 'import hid, importlib.metadata; assert importlib.metadata.version("hidapi") == "0.14.0.post4"' 2>/dev/null; then
  hid_module="$(PYTHONPATH="$cached_packages" "$python" -c 'import hid; print(hid.__file__)')"
  cp "$hid_module" "$res/python-packages/"
  for metadata in "$cached_packages"/hidapi-*.dist-info(N); do
    cp -R "$metadata" "$res/python-packages/"
  done
else
  "$python" -m pip install --disable-pip-version-check --no-compile --no-deps --upgrade \
    --target "$res/python-packages" -r "$root/tools/requirements.txt"
fi
PYTHONPATH="$res/python-packages" "$python" -c 'import hid; print("HID dependency ready")'

cat > "$bundle/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict><key>CFBundleExecutable</key><string>CodexPad</string><key>CFBundleIdentifier</key><string>local.macropad.codexpad</string><key>CFBundleName</key><string>Codex Pad</string><key>CFBundleDisplayName</key><string>Codex Pad</string><key>CFBundlePackageType</key><string>APPL</string><key>CFBundleIconFile</key><string>CodexPad.icns</string><key>CFBundleShortVersionString</key><string>0.3.1</string><key>CFBundleVersion</key><string>8</string><key>NSHighResolutionCapable</key><true/><key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict></dict></plist>
PLIST
xcrun swiftc -swift-version 5 -O -framework AppKit -framework WebKit -module-cache-path "$root/local-tooling/macos-app/build/module-cache" CodexPad.swift -o "$bundle/Contents/MacOS/CodexPad"
/usr/bin/codesign --force --sign - --timestamp=none "$bundle"
/usr/bin/codesign --verify --deep --strict "$bundle"
echo "$bundle"
