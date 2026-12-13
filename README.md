# Spell Checker — v0.2 alpha

A local visual proofreader for design and video review. A small floating widget toggles screen scanning and draws click-through spelling (red) and grammar (blue) marks over the visible text. No account, paid API, cloud OCR, GPU model, telemetry or screenshot files. Source prototype, not a signed installer or verified production application.

## Windows 10/11 (64-bit)

1. Extract the archive. Install Python 3.12 (64-bit) from https://www.python.org/downloads/ including the launcher and Tcl/Tk.
2. Ensure English Basic typing/OCR is installed in Settings → Time & language → Language & region.
3. Double-click `Install.bat`, then `Start.bat`. Internet is needed for the initial dependency installation only.
4. Click **Start** in the floating pill for live monitoring, **Pause** to stop, **Scan** for a single frame, or **···** for controls and Quit. **Clear** dismisses manual scan marks. Drag the status area to move the pill. Ctrl+Alt+S scans, Ctrl+Alt+P toggles/clears and Ctrl+Alt+O opens settings. The monitor under the cursor is scanned. The widget may briefly disappear during capture if exclusion is unsupported.

For a design canvas, click **Area** and drag around just the copy you want to proofread (Esc cancels). This scans the selection once; **Scan** and **Start** reuse those screen coordinates until you choose **··· → Use whole monitor** or quit. Choose a new area if the design moves. Windows enlarges small captures before OCR; very small text in whole-monitor scans is limited to close spelling matches. Spelling checks skip identifier-like tokens such as asset paths and all-caps acronyms.

Under **··· → Personal dictionary**, save names and brand spellings separated by commas. Exact matches are protected, and a single unambiguous one-edit typo in a flagged word can suggest the saved spelling. Distant spelling guesses are omitted. Only one Windows scanner runs per desktop session, even if you launch another copy of the project.

Click a colored correction label to copy its replacement, then paste it in your editor. The outlines and empty space remain click-through. For crowded or hidden labels, open **···**, select a result and choose **Copy suggestion**. Explanations and deletion-only suggestions aren't copied. Nothing is automatically edited.

If you are updating an earlier v0.2 alpha install that failed with `get_available_recognizer_languages`, rerun `Install.bat` before launching. It installs the WinRT packages needed by the corrected OCR code. If `py` is unavailable but `python --version` reports Python 3.12, run `python -m venv .venv` and `.venv\Scripts\python.exe -m pip install -r requirements.txt` from the project folder instead.

## macOS 14 Sonoma or newer (Apple Silicon and Intel target)

1. Extract the archive and install Python 3.12 from https://www.python.org/downloads/macos/.
2. Open Terminal, type `cd ` (with trailing space), drag the extracted folder into Terminal and press Enter.
3. Run `bash Install-mac.command`, then `bash Start-mac.command`.
4. Click ON/OFF or SCAN. On first use, allow the requesting process (Terminal/Python) under System Settings → Privacy & Security → Screen & System Audio Recording (wording varies), then restart the app. No microphone permission is needed. If the permission is not shown, follow the macOS prompt.
5. Click ··· to edit the ignored-word dictionary or quit. The app scans the current main screen. Mac global hotkeys and a configurable interval UI are not implemented yet.

## How it works

Both versions start paused. Live mode takes individual frames in memory, then waits 3 seconds by default after each completed scan. It does not produce a video recording. Pause stops new scans and invalidates any in-flight result (a capture already started can finish). Manual results remain until cleared or rescanned. Annotations may lag when the screen changes; for accurate video review pause on each title/subtitle. No exhaustive frame-by-frame timeline checking. The app checks visible text only, including unrelated application chrome. Protected content and stylised, tiny or rotated text may be missed. English only; British English is the default. The grammar checker lints each OCR line separately, so multi-line sentences and creative fragments may be misread.

- Windows: MSS/GDI capture, Windows.Media.Ocr, Tkinter/Win32 overlay and floating widget. Unchanged screenshots skip OCR/linting. Settings at `%LOCALAPPDATA%/SpellChecker/settings.json`.
- macOS: ScreenCaptureKit still-frame capture, Apple Vision (language correction disabled), AppKit widget and overlay, PyObjC bridges. Settings at `~/Library/Application Support/SpellChecker/settings.json`. Mac currently checks every sampled frame.
- Shared: Harper via unofficial `harper-py` Rust bindings, word-offset mapping, custom spelling ignore list. No Java or LLM runtime.

No screenshot or OCR text is intentionally written to disk by the application. Results are held in process memory. Pause before passwords, confidential windows and screen sharing; overlay could appear in recordings. This is not a guaranteed privacy boundary. No startup-on-login or hidden recording. Initial dependency installation requires internet; runtime code does not call a remote service.

## Validation and known limitations

Python syntax checks and ten platform-independent annotation tests passed. On Windows, the scan worker processed a generated image in memory through native OCR and Harper, including spelling and grammar suggestions, cached results and ignored words. A Windows desktop smoke test also used the floating Scan control to capture a visible test sentence, recognised a misspelling, displayed the overlay and cleared it. A cropped desktop test verified that a typo outside the selected area was excluded, the visible correction received pointer hit tests, and empty overlay space passed them through. Mixed-DPI placement still needs device testing. The macOS application and its permission flow still need runtime testing. No CPU, memory, battery or latency benchmarks. Mixed-DPI/multi-monitor, full-screen applications, overlay exclusion and Gatekeeper behavior need testing. No signed executable, DMG, tray/menu bar menu or auto-updater. On Windows the console remains open; close it if hotkeys and controls become unavailable. Mac launch failures can be diagnosed in Terminal. Do not publish as production-ready without device testing and dependency review.

Run tests: `python -m unittest discover -s tests -v`.

## Repository layout

```text
src/app.py       Windows floating widget, controls, hotkeys and overlay
src/engine.py    Windows screen capture, OCR and Harper integration
src/core.py      Platform-independent lint-span and screen-coordinate mapping
src/mac_app.py   macOS floating widget and permissions flow
src/mac_engine.py  macOS capture, Vision OCR and Harper integration
tests/           Platform-independent unit tests for the mapping and filtering logic
Install.bat      Windows 10/11 setup helper
Start.bat        Windows launcher
Install-mac.command / Start-mac.command  macOS setup and launch helpers
```

## Developer setup

The app is intentionally run from source. Clone the repository, then use the
platform instructions above. To run the platform-independent tests without
starting the desktop UI:

```bash
python -m unittest discover -s tests -v
```

On Windows, syntax-check the source with:

```powershell
.venv\Scripts\python.exe -m compileall src tests
```

The Windows runtime imports native WinRT modules only after the app starts, so
the shared mapping tests remain runnable on other platforms. Keep changes to
`src/core.py` platform-neutral and add a regression test when changing issue
filtering, suggestion selection, or coordinate mapping.

## Troubleshooting

- **The app says English OCR is unavailable:** install **English Basic typing/OCR** in Windows Language & region, then restart the app.
- **The installer cannot find Python:** install Python 3.12 (64-bit) and enable the Python launcher, or follow the manual virtual-environment command in the Windows section.
- **macOS shows no text:** grant Screen & System Audio Recording permission to the process that launches the app, then fully restart it.
- **The overlay is not aligned:** test at 100% display scaling first. Mixed-DPI and multi-monitor setups still need device-specific validation.
- **A second copy will not start on Windows:** only one scanner is allowed per desktop session so the app does not OCR its own labels.
- **A correction is not copied:** click the colored suggestion label, or open the controls panel, select the result, and choose **Copy suggestion**. The app never edits the source application automatically.

For a useful bug report, include your operating system, Python version, display
scaling, monitor arrangement, and the exact error shown in the terminal or
controls panel. Do not include screenshots or OCR text from confidential work.

## Roadmap

Window selection and macOS region selection; more robust change detection and coordinate alignment; project dictionaries and dialect selector; macOS copyable correction tags; keyboard shortcuts on macOS; timestamp-based video audit; signed installer packages; benchmarking and accessibility testing.

## License

MIT for this source (see LICENSE). Third-party components have their own licenses. Windows OCR and Apple Vision/ScreenCaptureKit are proprietary system APIs. Harper and its unofficial Python bindings are Apache-2.0. Review dependencies and their redistribution obligations before bundling binaries. References: https://github.com/Automattic/harper ; https://pypi.org/project/harper-py/ ; https://developer.apple.com/documentation/screencapturekit ; https://developer.apple.com/documentation/vision .
