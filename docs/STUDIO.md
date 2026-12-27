# Tiivoo Studio for Windows

Studio renders an editable 128 × 128 launcher on the computer. It can run minimized. The factory launcher stays on the speaker. The PC must remain awake and connected for updates.

## Windows download

1. Get **Tiivoo-Studio-Windows-x64.zip** from [GitHub Releases](https://github.com/eshomali/tiivoo-2-custom-sdk/releases/latest). The separate GitHub source archive needs a compiler.
2. Extract the whole ZIP to a writable local folder such as **D:\\Apps**. Use **Tiivoo Studio.exe** inside that folder. The current build is unsigned. Compare its ZIP hash with the release checksums before running. Follow your organization's software policy.
3. The first start needs Internet access. The bundled [uv tool](https://github.com/astral-sh/uv) prepares CPython 3.13.18 and installs the pinned, hash-checked Windows wheels into the local **.runtime** directory. It requires neither a global Python installation nor a compiler. The first download can take several minutes. Later launches reuse the environment. Reserve 1 GB of writable space.
4. Once the preview opens, use the connection steps below. Exit before upgrading. Extract each new release into a fresh folder, keeping its runtime separate. If you move an existing installation or setup fails, extract a fresh copy and launch from that folder.

Optional commands from PowerShell inside the extracted folder

~~~powershell
& '.\Tiivoo Studio.exe' --home
& '.\Tiivoo Studio.exe' --agents --connect
& '.\Tiivoo Studio.exe' --usb-tracks --connect
& '.\Tiivoo Studio.exe' --adapter --home
& '.\Tiivoo Studio.exe' --switch-lab
~~~

Choose one command per launch. Close the current instance before starting another. To run the SDK tools inside the ZIP after first launch, use **.runtime\\env\\Scripts\\python.exe** instead of the **.venv** interpreter in the source instructions.

## Build from source

Use Windows 11 x64, Python 3.13 x64 and Visual Studio Build Tools with Desktop development with C++. Run in PowerShell from the root of the extracted repository.

~~~powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --only-binary=:all: --require-hashes -r requirements-studio.txt
.\tools\build-ui.ps1
.\.venv\Scripts\python.exe run_studio.py --home
~~~

The C build creates `.work\ui-build\tiivoo_ui.dll`. Run the application from its project root. Rebuild the DLL after editing the C source or header. The SDK module is available directly in this checkout.

## USB joystick

From Studio 0.3.0 onward you can change Resources views with the joystick on a closed Tiivoo-2. Windows also receives Previous and Next Track. Pause playback first and use a queue where track changes are acceptable. Some knob shortcuts send the same commands.

1. Connect the speaker to the PC with a USB **data** cable. Select **USB audio** on the speaker, return to the clock and leave Windows Bluetooth on for the display.
2. Close other display writers. From the extracted Windows folder, run `& '.\Tiivoo Studio.exe' --usb-tracks --connect`. From a built checkout use `.\.venv\Scripts\python.exe run_studio.py --usb-tracks --connect`. Add `--agents` if you also want the optional usage readers.
3. Select **Resources** in Studio if needed. Wait for **USB audio**, **Live on speaker** and **Speaker connected**. Nudge Right to move from **PC + agents** to **PC only**. Nudge Left to go back. This also works minimized. The speaker sends input over USB while the PC sends frames over Bluetooth LE.
4. Use the desktop controls for Open and Back. On the tested speaker, Up and Down briefly brought up the clock and a loading screen. Allow Resources to return. No usable click or Back event was observed. Avoid double-pressing Back because it can change source.

The feature is opt-in. Leave off `--usb-tracks` on your next launch to disable it. It disables volume-based navigation during that session. It cannot run alongside `--adapter` or `--switch-lab`. Music and Radio return Home on a second desktop click in this mode. Use **Release screen** for factory playback controls.

If horizontal nudges do nothing, check the USB data connection and the actual audio source. Disconnect other devices with the same USB IDs. See [physical input and diagnostics](PHYSICAL-INPUT.md) for how to distinguish USB events from a display issue.

## Switch lab

Use **`--switch-lab`** in Studio 0.2.0 or newer to try the [candidate contact pairs](../adapter/CONTACTS.md) without opening a speaker. From a built source checkout run `.\.venv\Scripts\python.exe run_studio.py --switch-lab`. The lab opens on Home, uses temporary settings and leaves your normal Studio preferences alone. It is separate from `--adapter`.

![Switch lab showing a simulated Right press and Music selected in the native launcher](switch-lab.png)

1. Click a labeled switch, or use the arrow keys, Enter and Esc. The positions refer to the terminal layout seen from the front. Each press simulates a closure and release through the same debounce and report decoder as the Pico. The highlighted contact and hex line show **simulation**. No USB messages are sent.
2. Press **Click** on Resources. The PC counters continue updating. **Back** returns to Home. In this mode, both audio tiles also return Home on a second click. **Show on Tiivoo** is optional. Only use it if no other program is sending frames. A stock menu can still cover the image.
3. To check a sealed speaker with USB data connected, choose **Listen for 30 s**. The lower area counts actual reports from one matching USB Consumer Control interface and shows the last nonzero pair of bytes. Leave the knob alone while checking the joystick and Back. Use **Stop listening** to finish early. The listener makes no changes to audio, stores no recording and stops on close.

The tested Windows collection is interface 4, usage page `0C`, usage `01`, VID/PID `4C4A:4E55`. These identifiers can be shared by other products. Check which USB audio devices are attached. The listener declines multiple matches. Both press and release reports can count. USB media reports alone cannot identify which switch sent them. The lab only counts reports. Use [USB joystick](#usb-joystick) for live navigation.

## First connection

1. Start with **Preview**. Try the editor without the speaker. Click a tile, or use the arrows, Enter and Esc. Right-clicking the preview returns Home.
2. Turn on Bluetooth on the PC. Use Bluetooth or USB **audio** on the speaker. Display traffic still travels over Bluetooth LE in USB audio mode. Disconnect competing phone apps and close any other display writers.
3. Return the Tiivoo to an ordinary clock face. Click **Show on Tiivoo**. A recent device status is labeled **Live on speaker**. Stock menus can obscure an acknowledged image. If several Tiivoo-2s are nearby, use the exact address from the SDK scan with `--address`.
4. Use **Release screen** before returning to factory controls. The last image can remain on the panel until a stock screen replaces it. An in-flight transfer may finish after release. Closing the application ends updates.

## Customize the four tiles

- **Resources** shows CPU, RAM and the busiest GPU engine. Windows counters are sampled about five times per second. Bluetooth speed affects the delivered frame rate. A dash means no fresh sample. Click or press an arrow to change views.
- **Music** displays the reported source and volume. Click again to release the display for factory playback.
- **Radio** is a handoff to the factory controls. Studio does not tune FM or change the audio source. FM, card, line-in and unknown modes pause the display.
- **Settings** controls theme, menu style and resource layout. Use the desktop editor for per-color customization, ordering, hiding, renaming and startup selection. Names allow 1–9 ASCII letters, numbers, spaces or . + / -. Keep one tile visible.
- The optional **Volume knob** navigation infers turns from actual volume changes. Turn once to exit to Home, turn to select, pause for two seconds to open. This changes real volume. Other volume changes can also trigger it. It is disabled by default.
- **Original joystick** supports Left and Right in [USB joystick mode](#usb-joystick). The separate six-switch [adapter design](../adapter/README.md) is still unverified. In adapter mode both audio tiles return Home on click to preserve streaming.

## Options

Append these to the launch command. For example, launch `run_studio.py --agents --connect --minimized` using the Python executable above.

| Option | Behavior |
| --- | --- |
| `--home` | Open the grid or list instead of the saved app |
| `--connect` | Request temporary live output on launch, retry after disconnect |
| `--address ADDRESS` | Require an exact discovered device |
| `--minimized` | Keep the app on the taskbar |
| `--agents` | Opt in to local Codex and Claude readers for this run |
| `--adapter` | Enable the separate Pico controller and ignore knob navigation |
| `--usb-tracks` | Accept the speaker's Previous and Next Track reports as Left and Right in live USB audio |
| `--trace-input` | With `--usb-tracks`, log [USB and Bluetooth metadata](PHYSICAL-INPUT.md#trace-both-connections) locally for up to 15 minutes |
| `--tile PATH.png` | Replace the Radio slot with a local live PNG tile, using separate preferences |
| `--snapshot` | Capture an offline preview then exit, disabling Bluetooth, AI and adapter access |
| `--verify` | Record aggregate transport counts, page and source for up to ten minutes |

## AI monitoring and privacy

The default launch reads local PC counters. It doesn't start the account readers. To opt in, close Studio, restart with **--agents**, then select **PC + agents** or **Agents only**. The optional readers use installations and sessions on your own PC. They can make requests through the installed providers. No API key is required by Studio. Keep this disabled on shared machines or in untrusted workspaces.

- Codex usage comes from the installed Codex app-server rate limits response. Activity uses the local thread index in read-only mode and recent session event files. Those files may contain private messages. Studio processes event types and life-cycle markers locally to derive status.
- Claude looks for the bundled Claude Desktop CLI, local session metadata and available desktop usage history. It can run an agent listing and a separate restricted **/usage** process in a recently used local Claude workspace. No prompts are submitted to a chat. Missing authentication, confirmation prompts, locale differences, changed schemas or unavailable CLIs can leave readings blank.
- Percentages show **remaining** five-hour and weekly limits. The readers reject stale windows. A waiting state is inferred from events and can lag the official UI. A recent completion remains visible briefly. Activity is aggregated, so a waiting agent can take precedence over a working agent.
- Display frames expose the information visible in the preview to the selected speaker. No session file or token is sent to it. Studio has no developer analytics. Never attach session logs, access tokens, account identifiers or device addresses to a public issue.

Settings live in `%LOCALAPPDATA%\TiivooStudio\studio.json` or `custom.json`. Optional snapshots and verification logs use the `.work` subdirectory there. Reset restores local layout defaults. To uninstall, close Studio and remove its extracted directory. The preferences directory may be retained or removed separately.

## Validate changes

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m unittest discover -s studio_tests
~~~

The second suite requires the built C renderer. Both suites use synthetic transport and account inputs. A passing test suite is independent of physical display, radio, Pico and switch operation.
