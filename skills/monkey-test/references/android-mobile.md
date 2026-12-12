# Mobile (Android / iOS) Monkey Testing

## Android: `adb shell monkey`
Prerequisite: target device/emulator visible in `adb devices`. **Use an emulator whenever possible.** If testing on a physical device, warn the user that random input may change settings, place calls, or interact with notifications, and obtain explicit confirmation first.

### Preparation
```bash
adb devices
PKG=com.example.app
adb shell pm list packages | grep "$PKG"      # verify installation
adb shell pm clear "$PKG"                     # reset initial state (clears app data; only with permission)
adb logcat -c                                 # clear logcat buffer
```

### Execution Template
```bash
SEED=42; OUT=monkey-runs/$(date +%Y%m%d-%H%M%S)-seed$SEED; mkdir -p "$OUT"
adb logcat -v threadtime > "$OUT/logcat.txt" & LOGCAT_PID=$!
adb shell monkey -p "$PKG" -s $SEED --throttle 300 \
  --pct-touch 45 --pct-motion 20 --pct-nav 10 --pct-majornav 10 \
  --pct-syskeys 0 --pct-appswitch 5 --pct-anyevent 0 \
  --monitor-native-crashes -v -v -v 3000 > "$OUT/monkey.log" 2>&1
kill $LOGCAT_PID
python3 parse_android_monkey.py "$OUT/monkey.log" --logcat "$OUT/logcat.txt" > "$OUT/summary.json"
```
- `-s`: PRNG seed. Same seed + same flags + same initial state produces the same event stream.
- `--throttle`: delay between events (ms). Keep the same value on replays for reproducibility.
- `--pct-*`: percentages must sum to ≤ 100%. Keep `--pct-syskeys 0` so home/call keys do not exit the app.
- `-p`: restricts launches to the specified package(s). Add helper packages (e.g., pickers) if the app relies on them.
- By default, Monkey stops at the first crash or ANR. Only pass `--ignore-crashes --ignore-timeouts` when surveying overall failure distribution (and still investigate the first failure first).
- Other useful flags: `--kill-process-after-error`, `--hprof` (heap dump), `--dbg-no-events` (launch only), `-c <category>`.

### Reading the Logs (`scripts/parse_android_monkey.py` summarizes these automatically)
| Pattern | Meaning |
|---|---|
| `:Monkey: seed=... count=...` | Seed and total event count |
| `// CRASH: <pkg> (pid N)` followed by `// Long Msg:` and stack trace | Java/Kotlin crash |
| `// NOT RESPONDING: <pkg>`, `ANR in` in logcat | ANR (Application Not Responding) |
| `// Monkey finished` | Completed all events without stopping |
| `Events injected: N` | Number of events injected (exact stopping point if aborted) |
| `FATAL EXCEPTION`, `*** *** ***` (tombstone) in logcat | Java crash / native crash |

Detailed ANR traces are available via `adb bugreport` (modern Android) or `/data/anr/`; native crashes are in `/data/tombstones/` (may require root).

### Reproduction and Shrinking
- Re-run 3 times with the same `-s`, same options, and reset initial state, and record the reproduction rate.
- `adb monkey` has no built-in shrinker. Instead:
  1. Binary-search the event count to find the smallest count that still crashes (with the same seed, prefixes are identical, so lowering the count truncates the sequence).
  2. Read the last events before the crash (`:Sending Touch (ACTION_DOWN): ... (x, y)`, etc.) from `-v -v -v` output and translate them into human-readable steps.
  3. If appropriate, turn those steps into a deterministic UI Automator / Espresso / Maestro test.

### When You Need a Smart Monkey
- Because `adb monkey` is coordinate-based (dumb), it may get stuck at a login screen. Options:
  - Start from an already logged-in test account and skip `pm clear`
  - Consider Fastbot2 (ByteDance, model-based + RL, Monkey-compatible CLI)
  - Write a seeded script using UI Automator or Appium that enumerates elements from `uiautomator dump`

## iOS
iOS has no built-in monkey tool. Using an iOS Simulator with an XCUITest that enumerates hittable elements via a seeded PRNG is the most practical approach (SwiftMonkey has been unmaintained since 2022, and Fastbot_iOS was archived in April 2025).

```swift
// UITests/MonkeyTests.swift (template)
import XCTest
struct SeededRNG: RandomNumberGenerator { var s: UInt64
  mutating func next() -> UInt64 { s &+= 0x9E3779B97F4A7C15; var z = s
    z = (z ^ (z >> 30)) &* 0xBF58476D1CE4E5B9; z = (z ^ (z >> 27)) &* 0x94D049BB133111EB; return z ^ (z >> 31) } }
final class MonkeyTests: XCTestCase {
  func testMonkey() {
    let seed = UInt64(ProcessInfo.processInfo.environment["MONKEY_SEED"] ?? "42")!
    var rng = SeededRNG(s: seed); print("MONKEY_SEED=\(seed)")
    let app = XCUIApplication(); app.launch()
    for step in 0..<300 {
      guard app.state == .runningForeground else { XCTFail("app not foreground at step \(step) seed \(seed)"); return }
      let buttons = app.descendants(matching: .button).allElementsBoundByIndex.filter { $0.isHittable }
      let fields = app.descendants(matching: .textField).allElementsBoundByIndex.filter { $0.isHittable }
      if !fields.isEmpty && Int.random(in: 0..<4, using: &rng) == 0 {
        let f = fields[Int.random(in: 0..<fields.count, using: &rng)]; f.tap(); f.typeText(["", "😀", String(repeating: "a", count: 500), "-1"].randomElement(using: &rng)!)
      } else if !buttons.isEmpty {
        let b = buttons[Int.random(in: 0..<buttons.count, using: &rng)]; print("step \(step): tap \(b.identifier) \(b.label)"); b.tap()
      } else { app.swipeUp() }
    }
  }
}
```
Run: `MONKEY_SEED=42 xcodebuild test -scheme <App> -destination 'platform=iOS Simulator,name=iPhone 16' -only-testing:<UITests>/MonkeyTests`
Crash logs: `~/Library/Logs/DiagnosticReports/`, `xcrun simctl spawn booted log show --last 10m --predicate 'process == "<App>"'`
