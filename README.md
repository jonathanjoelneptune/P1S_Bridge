# P1S Bridge 0.3.0

Run this on the Windows PC that runs Bambu Studio. It offers diagnostic, window-selection and opt-in settings tools via a **loopback-only** endpoint, `http://127.0.0.1:8787/mcp`. It cannot command the printer, launch jobs, change temperatures, start/stop prints, or execute arbitrary shell commands. With explicit local write opt-in, it can stage a new unsliced project copy containing validated settings; originals are never overwritten.

## 1. Clone and launch

Open PowerShell on your desktop:

```powershell
cd ([Environment]::GetFolderPath('Desktop'))
git clone https://github.com/jonathanjoelneptune/P1S_Bridge.git
cd P1S_Bridge
```

For future updates, stop the bridge (Ctrl+C), then run `git pull --ff-only` in this directory and relaunch. Do not clone again. Keep your project exports outside the Git repository; never commit credentials or printer data.



1. Stay in the cloned repository folder.
2. Install Python 3.11 or 3.12 from python.org if you don't already have Python and the Windows `py` launcher.
3. Run:

   ```powershell
   powershell -ExecutionPolicy Bypass -File .\Start-Bridge.ps1
   ```

   This sets up a local virtual environment and installs the declared dependencies. ExecutionPolicy Bypass applies only to this PowerShell process. Review the script first; do not change system execution policy. Keep the window open. Ctrl+C stops the server.

The default share folder is `%USERPROFILE%\Documents\DaydreamBridge\Shared`. The console displays the exact path. Use `-SharedFolder "C:\path\to\explicit-share"` if desired. The bridge reads only immediate project/slice files with .3mf or .gcode extensions and explicitly shared native process preset .json files. Do not use your entire Documents or Downloads directory as the share folder.

## 2. Share an actual slice

Open your known working P1S preset and Daydream process in Bambu Studio. Import the frame, save a Bambu Studio **project** (.3mf) in the share folder, slice the plate, and export the **sliced plate** (.gcode.3mf or .gcode) into that same folder. The latest exported files are detected when requested. Save/export again after changing settings. Unsaved Studio settings cannot be inferred from a saved project.

The bridge returns printer/process/filament settings, per-object brim overrides, transformed Z bounds, first-layer tool change sequence and extrusion feature bounds (including brim and prime tower). G-code is never executed. The actual first layer needs a recognized slicer layer marker; missing markers yield an explicit unknown result. Filament slots in sliced toolpaths are logical slicer slots, not actual AMS trays.

## 3. Optional live Studio preview

Restart with:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-Bridge.ps1 -CaptureStudio
```

This enables on-request Windows Graphics Capture of a specific Bambu Studio main window by window handle. Studio can be behind other apps and does not need keyboard focus. It must remain restored (not minimized). Call `list_studio_windows` then `select_studio_window` with the exact window ID if several instances are open. A single window is auto-selected when no selection exists. Restarting or closing the selected window may require selecting again. No desktop capture or focus-stealing fallback is used. Captured content is returned to the connected MCP caller; close private dialogs before capture. If disabled, the tool may return a saved plate thumbnail, not a live preview. Windows graphics capture must be verified on the actual PC.

## 4. Optional passive printer monitoring

On a P1S, open Settings > WLAN on the printer itself for IP and Access Code, and Settings > Device > Printer (or the bottom of Settings) for the serial number. Leave the current network and security settings unchanged. Keep the access code private.

If startup input is skipped or immediately fails, launch the already-installed Python directly from the repository folder in an interactive PowerShell window:

```powershell
.\.venv\Scripts\python.exe .\bridge.py --printer --capture-studio --write-settings
```

The 0.2.1 bridge repeats invalid IP and serial prompts instead of silently skipping telemetry. Type SKIP at either prompt to continue without printer monitoring. Access code input is hidden.

Restart with `-Printer`, optionally together with `-CaptureStudio`. The program will ask locally for the private printer IPv4 address, serial number, certificate confirmation and LAN access code. Never paste credentials into a chat message. Confirm the IP against the printer/router and trust the certificate only on your own LAN. The initial TLS handshake obtains the certificate without sending credentials; subsequent MQTT connection verifies the trusted certificate. The access code is held in local process memory, not saved to disk. It subscribes to the P1S report topic and waits for a passive report; it never publishes MQTT commands. Firmware/network setup may prevent status reporting. Do not disable security features merely to make it work.

If TCP 8883 is reachable but printer setup fails, run the standalone credential-free diagnostic:

```powershell
.\.venv\Scripts\python.exe .\bridge.py --probe-printer
```

It reports TCP connection and TLS handshake stages separately, with a TLS 1.2-only retry on handshake failure. It does not send MQTT credentials, change printer settings, or start the bridge. No cipher-policy downgrade is attempted.

## 5. Optional write mode

Start with:

```powershell
powershell -ExecutionPolicy Bypass -File .\Start-Bridge.ps1 -Printer -CaptureStudio -WriteSettings
```

This explicitly enables the `stage_project_settings` tool for full unsliced Bambu Studio projects saved for a P1S with a 0.4 mm nozzle. A validated change writes a new copy to your shared folder. The original is unchanged. Only bounded process settings are supported: layer height, first layer heights/speeds/width, brim type/width/gap, wall loops, and optional first-layer logical filament order for a single plate. Any existing object-level override is reported for review. Open and re-slice the new copy in Studio. No direct hardware commands are supported yet.

## 6. Connect to ChatGPT privately

Recommended: OpenAI Secure MCP Tunnel, rather than exposing the local port or using a public unauthenticated tunnel.

- Official guide: https://developers.openai.com/api/docs/guides/secure-mcp-tunnels
- Official client: https://github.com/openai/tunnel-client
- Create a tunnel in the appropriate Platform organization and associate it with the intended ChatGPT workspace (account permissions required). Use a limited runtime key locally, never in chat.
- Install the supported client for your host following its current instructions. Run `tunnel-client help quickstart`, configure its local HTTP target as `http://127.0.0.1:8787/mcp`, and use `tunnel-client doctor --profile <name> --explain` to verify. Keep the client running.
- In ChatGPT Plugins choose **Add custom MCP server**, Connection **Tunnel**, select the newly created tunnel, review the discovered tools and install. Use only private authenticated tunnel access; the local bridge has no independent Internet-facing authentication.
- Start a new chat if required and ask the installed plugin to call `bridge_status`. Only after this succeeds do we have an end-to-end live connection.
- No need to forward router ports, expose the printer, or change printer firmware.

If Secure MCP Tunnel is not available for your account/Windows setup, use the same approved private connection method as your existing local MCP integration after verifying authentication; don't publish this unauthenticated endpoint on the Internet. We can walk through this step together.

## Tools

| Tool | What it returns |
|---|---|
| bridge_status | Version, opted-in capabilities, recent shared export names/timestamps |
| inspect_latest_project | Saved settings, object overrides and filament assignments, mesh Z bounds |
| inspect_latest_slice | Actual exported first-layer planned tool order, features and XY/Z bounds |
| get_studio_preview | On-request selected Studio window capture if enabled, otherwise saved plate thumbnail |
| list_studio_windows | Available Bambu Studio main windows and session-specific IDs |
| select_studio_window | Select a particular Bambu Studio window for future captures |
| list_shared_process_presets | List valid explicitly shared native user process presets |
| stage_daydream_process_preset | Create a new native-format process preset candidate from a matched saved P1S project and user preset |
| get_printer_status | Passive, timestamped printer report: state, progress, temperatures, layers if available |
| stage_project_settings | Optional validated settings changes in a NEW unsliced project copy |

## Validation and limits

The diagnostic release was tested against synthetic project and G-code exports and a local MCP integration test. The 0.2 settings writer was unit-tested for source preservation, validated changes, safety bounds and rejected paths. Windows capture and the physical P1S connection are not yet tested; the tunnel must be provisioned and connected on your PC. The bridge does not detect a failed first layer automatically or control the printer. The P1S report is passive and may be incomplete or unavailable. It does not continuously monitor your desktop or camera. The window preview requires opt-in, a restored target window and a compatible Windows graphics capture session. Always verify printed parts physically and keep the human in control of the printer.

Run the parser tests with `.venv\Scripts\python.exe -m unittest -v` from the folder.

## 7. Reusable Daydream process preset

The version-controlled [recipe](profiles/daydream_p1s_0p20_recipe.json) specifies a provisional P1S 0.4 mm PLA fit-test process (0.20 mm layers, 15 mm/s initial perimeter, 20 mm/s initial infill, 0.50 mm initial line width, no brim). This is not a native import file. It preserves other process and filament settings. No brim is a fit-test baseline, not a proven adhesion fix.

1. Start the bridge with `-CaptureStudio -WriteSettings` and keep the secure tunnel running. Refresh the connected plugin tools if the new tools are not visible.
2. In Studio select your existing P1S 0.4 mm process preset and save the full unsliced project to Shared.
3. Use Help > Show Configuration Folder; find the matching saved user process JSON (typically under `user/<account>/process/`) and copy only that file to Shared. Never commit private configurations.
4. Call `list_shared_process_presets` and `stage_daydream_process_preset` with the exact filenames. The bridge validates the matching project and writes a new uniquely named native-format candidate to Shared without overwriting originals.
5. In Studio import the staged file using File > Import > Import Configs, select it, inspect the settings and slice. Native import compatibility still needs a real Windows test. The bridge does not directly edit Studio's active process or send print commands.

Alternatively, share the full unsliced project alone and use the existing `stage_project_settings` to create a modified project copy.
