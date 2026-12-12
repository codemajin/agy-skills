# Desktop GUI Monkey Testing

**Rule: Never hijack the host OS's real mouse and keyboard.** Run on Xvfb (Linux), Windows Sandbox or a VM (Windows), or a dedicated VM/user session (macOS). If running on the host is unavoidable, get explicit user approval first, keep `pyautogui.FAILSAFE` enabled (moving the cursor to the top-left corner aborts), and restrict clicks strictly inside the target window's bounding box.

## Linux (X11): Xvfb + `xdotool`
```bash
SEED=42; OUT=monkey-runs/desk-seed$SEED; mkdir -p "$OUT"
Xvfb :99 -screen 0 1280x800x24 & XVFB=$!; export DISPLAY=:99
./myapp > "$OUT/app.log" 2>&1 & APP=$!
WID=$(xdotool search --sync --onlyvisible --name "MyApp" | head -1)
python3 - "$SEED" "$WID" "$APP" "$OUT" <<'PY'
import random, subprocess, sys, json, time, os
seed, wid, pid, out = int(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4]
rng = random.Random(seed)
geo = dict(l.split("=") for l in subprocess.check_output(["xdotool","getwindowgeometry","--shell",wid], text=True).split())
X, Y, W, H = (int(geo[k]) for k in ("X","Y","WIDTH","HEIGHT"))
KEYS = ["Return","Escape","Tab","BackSpace","Delete","Up","Down","Left","Right","ctrl+z","ctrl+a"]  # exclude Alt+F4, etc.
TEXTS = ["", "a"*500, "😀", "-1", "0", "../../etc/passwd", "<b>x</b>"]
log = open(os.path.join(out, "actions.jsonl"), "w")
for step in range(300):
    a = rng.choices(["click","rclick","type","key","scroll"], [50,5,20,20,5])[0]
    if a in ("click","rclick"):
        x, y = X + rng.randrange(W), Y + rng.randrange(H)
        cmd = ["xdotool","mousemove","--sync",str(x),str(y),"click","1" if a=="click" else "3"]
    elif a == "type":  cmd = ["xdotool","type","--delay","5", rng.choice(TEXTS)]
    elif a == "key":   cmd = ["xdotool","key", rng.choice(KEYS)]
    else:              cmd = ["xdotool","click", rng.choice(["4","5"])]
    log.write(json.dumps({"step":step,"cmd":cmd})+"\n"); log.flush()
    subprocess.run(cmd, timeout=5)
    time.sleep(0.05)
    try: os.kill(pid, 0)
    except ProcessLookupError: print(json.dumps({"crash_at_step":step,"seed":seed})); break
PY
kill $APP $XVFB 2>/dev/null; wait 2>/dev/null
```
- **Oracles**: app process exits (capture exit code/signal with `wait $APP`), errors in `app.log`, error dialogs (`xdotool search --name "Error|Warning"`), unresponsiveness (`xprop` / `_NET_WM_PING` or pinned CPU).
- **Evidence**: `import -window root "$OUT/shot.png"` (ImageMagick) or `xwd`.
- **Shrinking**: write a replay script for `actions.jsonl` and apply `ddmin` from `oracles-and-reproduction.md`.
- Note: `xdotool` does not work on native Wayland; run the app under X11/XWayland on Xvfb.

## Windows
- **Smart monkey**: use `pywinauto` (`backend="uia"`) to enumerate `descendants()`, filter by `is_enabled() and is_visible()`, and randomly invoke `click_input()` or `type_keys()` with a seeded RNG. `FlaUI` (.NET) provides the same capability.
- **Dumb monkey**: `pyautogui` with `pyautogui.FAILSAFE = True`, targeting only inside the window rectangle retrieved via `pygetwindow`.
- **Oracles**: `psutil.Process(pid).is_running()`, Windows Event Log (Application Error, Event ID 1000), WER crash dumps.
- Run inside Windows Sandbox or a VM.

## macOS
- Use XCUITest targeting the macOS app (same pattern as the iOS template in `android-mobile.md`).
- For lightweight scripts, use `cliclick` + AppleScript (requires Accessibility permissions). Crash logs are in `~/Library/Logs/DiagnosticReports/`.

## Electron / Web-Based Desktop Apps
Launch via Playwright's `_electron.launch({ args: ['main.js'] })`, grab `firstWindow()`, and reuse the techniques from `web-ui.md`.
