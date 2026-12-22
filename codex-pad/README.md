# Codex Pad

A macOS companion for the three-button CH552G macropad. It follows local Codex Desktop sessions and drives the RGB LEDs over USB. Dedicated firmware delivers physical input through a vendor HID interface, so the application does not need global keyboard monitoring or Accessibility permission.

## Behavior

| State | LEDs | Physical buttons |
| --- | --- | --- |
| Idle | Green sequence across the three LEDs (dial press temporarily mutes) | Inactive |
| Working | Independently randomized RGB colors and brightness | Inactive |
| Question | One constant color per eligible answer | Select the corresponding answer |
| Unread completion | Green simultaneous pulse | Inactive |
| Unread failure or interruption | Red simultaneous pulse | Inactive |
| Codex state unavailable | Dim white | Inactive |

An unanswered question has priority over the other modes. Work takes priority over an unread result while another session remains active. The unread indicator persists in the session list until Codex marks the result read and returns as the LED state once the work ends. Clicking **Open** switches to that conversation using its Codex deep link.

The encoder adjusts a master brightness multiplier in firmware. Pressing it during idle toggles temporary lighting mute, cleared at the next state change. During other modes pressing it toggles the physical button lock. Questions display a compact amber lock indicator next to the heading while the physical keys are locked; the window size remains stable. Presses are represented by release counters and measured hold times; the host binds them to the current request. A new request must remain visible long enough for its LED mapping to settle, and previously held keys must be released before its buttons are armed. Persistent choices require a 1.5-second hold or confirmation in the interface. The application generates animation frames in RAM without writing them to EEPROM.

## Current versions and installation

- Application: `/Applications/Codex Pad.app`.
- Firmware: 1.1.2, HID protocol 8, derived from [Tastierino commit c144526](https://github.com/iamvaleriofantozzi/Tastierino/tree/c14452609c5fd81f97be864398992ab433961177).
- Control server: loopback `127.0.0.1:8767`, using an ephemeral authentication token. The app opens its own window and floats it above other windows when a question requires attention.
- `app/` contains the Python daemon, native Swift shell, browser UI and question bridge.
- `firmware/` contains the original extension and a build script against the pinned upstream firmware.
- `tests/` covers state priority, palettes, request IDs, expiry and confirmation constraints.

The old Tastierino configurator and Codex Pad should run individually because they address the same USB interface. The dedicated firmware does not emit ordinary keyboard or media-key events.

### App 0.2.0 — compact interface

The dashboard presents project names, one-line thread summaries with URLs removed, current status, brightness and the physical button lock. When a question arrives, the same window switches to a compact Hebrew right-to-left question view with numbered, colored answers and expandable technical permission details. The normal dashboard is restored after the question is answered. A persistent choice made on screen uses an inline confirmation instead of a second popup.

The user authorized the specific setting `[mcp_servers.codex-pad.tools.ask] approval_mode = "approve"`, which removes the redundant approval for displaying a question. The existing permission hook still handles actual action approvals. The updated tool advertises local read-only behavior. The user confirmed the new question view was clearer and appeared without the preceding permission popup. [Codex per-tool MCP configuration](https://learn.chatgpt.com/docs/extend/mcp).

App 0.2.4 also honors that explicit per-tool setting within the permission hook itself. When the exact installed local `codex-pad.ask` display-only tool has the approved configuration, the hook permits displaying the question without presenting an approval-for-the-question dialog. All other requests continue through the original permission workflow. The green and red responses in a regular question are its actual options; in an action approval, green approves the single request, orange defers the decision to Codex's original interface, and red declines. The user tested the corrected ordinary question and confirmed that its actual answers appeared directly.

### App 0.2.3 — full-screen and multiple displays

The question view uses a dedicated non-activating AppKit panel. Its collection behavior joins other applications' full-screen Spaces, and its window level keeps it above normal windows. The application chooses the focused display from the frontmost application's window geometry and holds the display selection throughout question resizing. A **מסך השאלות** menu permits an optional fixed-display preference. Only window geometry and process identifiers are used, without requesting Screen Recording or Accessibility access.

The user tested from a different application's full-screen Space and confirmed that the revised question appeared on the correct monitor. The local placement diagnostic independently reported matching selected and actual displays and that the question was visible on the active Space. [Apple's full-screen collection behavior](https://developer.apple.com/documentation/appkit/nswindow/collectionbehavior-swift.struct/canjoinallapplications).

### App 0.3.0 — keyboard orientation, language and app icon

The dashboard provides **Keyboard orientation** and **Language** controls. The default orientation is dial on the left, matching the rotated physical keyboard. The controller transforms both RGB/brightness frames and physical button release indices to match the left-to-right positions displayed in the dashboard and question panel. For the right-hand dial orientation, the device's original order is used. The selected orientation and language are stored locally in the application's settings file and restored when reopened.

The interface, question controls, generated approval labels and native menu support Hebrew (RTL) and English (LTR). Questions, answer labels and session names supplied by Codex retain their original wording. The application bundle includes a custom macOS icon showing the dial and three colored keys, generated at native resolutions by `app/MakeIcon.swift`. The dedicated firmware remains 1.1.1. The installed application was checked in both languages, and the user confirmed the three-color question mapping with the dial physically on the left.

### App 0.3.1 and firmware 1.1.2 — dial controls

Fast encoder rotation now uses a two-contact quadrature decoder sampled by Timer 2 at approximately 2 kHz, eliminating direction inference from a delayed single-contact debounce. A valid complete electrical cycle adjusts the master brightness, with invalid transitions discarded and bounce cancelled.

Host frames indicate idle mode using bit 0 of byte 14. Pressing the dial in idle mode temporarily mutes lighting; a second press or a transition to another mode restores the display while preserving brightness and the button-lock state. In other modes the dial press toggles the key lock. The question window now shows an amber lock banner with explicit unlock guidance. The user verified the improved rapid rotation and lock indicator; the direct HID test verified idle mute, automatic restoration and lock preservation.

Firmware 1.1.2 was backed up and flashed with WCHISP verification. Its 13,331-byte image has SHA-256 `1af1d9314dfb32ad9858511b501867a3482790b1619f1288e9333133f90e81de`.

### App 0.3.2 — compact lock indicator

The question header displays an amber lock badge with a short reminder to press the dial to unlock. The badge reserves header space when hidden, and the question footer keeps the same wording as the dial is locked or unlocked. The choice positions and popup height remain unchanged. Layout comparisons passed at 440 and 590 CSS pixels in Hebrew and English, with and without queued questions.

## Codex integration

The observer reads the local Codex Desktop SQLite catalog, turn history and read receipts. Those database schemas are internal to the installed client, so the adapter must be checked when Codex versions change. The observer additionally recognizes structured unanswered question calls in the active session log. When there is no supported reply channel, it displays the question and opens the original conversation for an answer.

Two explicit integrations handle actual responses:

- The global `codex-pad` MCP tool `ask` submits a structured user question to the application. MCP tools are discovered when a Codex session loads its configuration. The global user guidance prefers this tool when it is available and falls back to the original question mechanism. The installed tool was discovered and exercised from the active Codex conversation.
- The `PermissionRequest` hook forwards an eligible request to the popup. The green and red choices allow or deny that specific request. The amber choice defers to Codex's original approval UI, including any broader permission options. The user confirmed the review and trust of the configured hook in Settings → Hooks. If the app is stopped or a request times out, the hook returns no decision so the normal approval flow continues. The requested approval scope remains governed by Codex's own settings.

An already-running chat may need a new session before the newly registered MCP tool is available. The documented app-server control socket was not running on this Mac, so this prototype does not attach directly to the Desktop client's internal transport or send responses to arbitrary native Codex questions. [Codex hooks documentation](https://learn.chatgpt.com/docs/hooks) and [app-server protocol](https://learn.chatgpt.com/docs/app-server).

## Verification and recovery

Before flashing the dedicated firmware, the installed Tastierino configuration was read and its DataFlash was dumped twice. Both 128-byte dumps matched. The CH552 identity was checked against the original backup. WCHISP wrote and verified the 12,709-byte application image. The new firmware was detected as version 1.1.0. The live observer detected an active Codex session and an unread result. A physical press of the green button in a test question delivered its answer and returned the LEDs to the working animation. Encoder brightness changes were also read back. Three subsequent questions were sent through the actual registered Codex MCP tool and the user confirmed clockwise brightness increase, button lock and unlock, and rejection of a short press followed by successful prolonged press on a persistent choice. No real permission was granted by those test questions.

`firmware-installed` preserves the replacement image, both pre-upgrade DataFlash reads, the original Tastierino firmware binary and verification logs. `local-tooling/codex-pad-firmware/pre-upgrade-config.json` preserves the pre-upgrade keymap. The previous firmware can be restored over ISP using the previously verified Tastierino binary. The custom firmware retains software bootloader entry and the original power-on button method.

### Firmware 1.1.1 — animation brightness fix

The user reported that the LEDs went dark after extended operation. In 1.1.0 each streamed frame invoked Tastierino's legacy dip-and-fade operation, which could capture a partially restored brightness as the target for the next frame. The master brightness multiplier was also applied before gamma correction, producing excessive dimming. Version 1.1.1 commits complete streamed frames directly and applies the master multiplier after gamma correction. The new 12,871-byte image was flashed after two matching DataFlash backups. WCHISP returned `Verify OK`, the application detected version 1.1.1 and the user confirmed all three lights were visible again. Both versions are archived.

## Development

From the project root:

```sh
python3 -m unittest discover -s codex-pad/tests -v
python3 codex-pad/firmware/build.py
codex-pad/app/build.sh
```

The verified build uses SDCC 4.6.0 and the pinned Tastierino source. A fresh checkout reproduces the exact firmware image. Third-party binaries and device-specific backups stay outside the tracked project files. Follow the [full installation guide](../docs/installation.md) to obtain dependencies, build, flash and integrate Codex. `install_integration.py` records the hook and routing configuration. Register the MCP server with the official Codex CLI:

```sh
codex mcp add codex-pad -- /usr/bin/python3 '/Applications/Codex Pad.app/Contents/Resources/bridge.py'
```
