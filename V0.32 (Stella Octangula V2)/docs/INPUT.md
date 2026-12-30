# Keyboard, mouse, controllers and touch

[V0.32 reference](../REFERENCE.md) · [3D mouse interaction](STELLA_3D_REDE.pt-BR.md) · [Examples in Portuguese](GUIA.pt-BR.md) · [Key names](#key-names) · [Mouse](#mouse) · [Controllers](#controllers) · [Touch and sensors](#touch-and-sensors)

Use `tre.keyDown("W")` to walk and `tre.keyPressed("Space")` to jump once. Start a window before reading input. Each `flip()` presents all views and polls devices. The next loop iteration sees that poll. Calling a query twice in the same frame does not consume it.

| What happened by the end of the latest poll | `keyDown` | `keyPressed` |
| --- | --- | --- |
| No press, key is up | False | False |
| Pressed and still down | True | True |
| Held across the next poll, including OS repeat | True | False |
| Pressed and released within one poll | False | True |
| Released after being held in an earlier poll | False | False |

A press is a Boolean, so multiple presses between polls collapse into one. For a release transition, compare the previous and current held states. A tap entirely between samples cannot be reconstructed from held states alone. Pausing simulation keeps input active. In a multi-window game, select the window with `useWindow(id)` before reading its events. Held keyboard and mouse queries check focus. Use one `flip()` after drawing all windows.

## A complete example

Move with WASD or arrows. Hold either Shift to sprint and tap Space to switch colors. The same movement speed applies along diagonal and straight paths. Movement uses simulation seconds, so pausing the game also stops motion.

```python
import math
import tre

tre.start(800, 450, "Input")
try:
    tre.setFPS(120)
    x, y = 400.0, 225.0
    player = tre.loadHud("circle", pos=(x, y), size=(36, 36))
    blue = True
    while tre.running() and not tre.keyPressed("Escape"):
        held = tre.keyDown
        dx = (held("D") or held("Right")) - (held("A") or held("Left"))
        dy = (held("S") or held("Down")) - (held("W") or held("Up"))
        speed = 360 if held("Left Shift") or held("Right Shift") else 180
        step = speed * tre.deltaTime() / max(1.0, math.hypot(dx, dy))
        w, h = tre.resolution()
        x = min(w - 18, max(18, x + dx * step))
        y = min(h - 18, max(18, y + dy * step))
        if tre.keyPressed("Space"):
            blue = not blue
        player.pos(x - 18, y - 18)
        player.color((40, 180, 255) if blue else (255, 170, 20))
        player.render()
        tre.flip()
finally:
    tre.quit()
```

## Key names

TRE accepts SDL2 physical scancode **names**. Pass one string, without extra spaces. Case is ignored. These names describe physical positions against a US reference layout. A Brazilian ABNT2 keyboard, an AZERTY layout or an input method may produce different text. This interface handles game controls. It does not deliver typed characters, dead-key composition or text input events.

| Key label | String to pass | Common invalid spelling |
| --- | --- | --- |
| Enter or ↵ | `"Return"` | `"Enter"` |
| Esc | `"Escape"` | `"Esc"` |
| Space bar | `"Space"` | `" "` |
| Ctrl | `"Left Ctrl"` or `"Right Ctrl"` | `"Ctrl"` |
| Shift | `"Left Shift"` or `"Right Shift"` | `"Shift"` |
| Alt | `"Left Alt"` or `"Right Alt"` | `"Alt"` |
| Windows / Super | `"Left GUI"` or `"Right GUI"` | `"Win"` |
| Page Up / Page Down | `"PageUp"` / `"PageDown"` | `"Page Up"` |
| Print Screen | `"PrintScreen"` | `"Print Screen"` |
| Numpad Enter / 1 | `"Keypad Enter"` / `"Keypad 1"` | `"KP Enter"` / `"Numpad 1"` |

**Built-in shortcuts.** F11 and Alt + Return toggle fullscreen on a fresh press. The press is still reported to your game. Binding a second fullscreen toggle to them can undo the first.

**Invalid names.** An unknown key raises `ValueError`, even if the key is up. Validate player bindings when loading settings. Save canonical names instead of numeric scancodes. A recognized name does not guarantee a physical switch, driver event or permission to receive a system shortcut.

### Complete catalog

The lists below contain 226 distinct names verified in TRE with SDL 2.32.4. Some extended keys depend on the SDL version, hardware and OS. Each block is a JSON array that can also be pasted into Python. For a character such as `?`, check the underlying key and modifier separately. On a US layout the question mark is Shift and `"/"`.

#### Letters and number row

```json
[
  "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N",
  "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X", "Y", "Z", "1", "2",
  "3", "4", "5", "6", "7", "8", "9", "0"
]
```

#### Editing and punctuation

```json
[
  "Return", "Escape", "Backspace", "Tab", "Space", "-", "=", "[", "]",
  "\\", "#", ";", "'", "`", ",", ".", "/"
]
```

#### Function keys

```json
[
  "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11",
  "F12"
]
```

#### Function keys above F12

```json
[
  "F13", "F14", "F15", "F16", "F17", "F18", "F19", "F20", "F21", "F22",
  "F23", "F24"
]
```

#### Modifiers

```json
[
  "Left Ctrl", "Left Shift", "Left Alt", "Left GUI", "Right Ctrl",
  "Right Shift", "Right Alt", "Right GUI", "ModeSwitch", "CapsLock"
]
```

#### Navigation, arrows and system keys

```json
[
  "PrintScreen", "ScrollLock", "Pause", "Insert", "Home", "PageUp",
  "Delete", "End", "PageDown", "Right", "Left", "Down", "Up"
]
```

#### Numeric keypad

```json
[
  "Numlock", "Keypad /", "Keypad *", "Keypad -", "Keypad +",
  "Keypad Enter", "Keypad 1", "Keypad 2", "Keypad 3", "Keypad 4",
  "Keypad 5", "Keypad 6", "Keypad 7", "Keypad 8", "Keypad 9", "Keypad 0",
  "Keypad .", "Keypad =", "Keypad ,", "Keypad = (AS400)"
]
```

#### Application and power

**Check the context-menu key after opening the window.** TRE with SDL 2.32.4 in the Linux offscreen test accepts both `"Application"` and `"Menu"` as distinct names. On Ubuntu 24.04 with X11 and SDL 2.30.0, `"Application"` raises `ValueError`. Offer `"Menu"` as an alternative and a configurable keyboard shortcut for devices with no menu key. The two names can refer to different positions. See [remapping](#remapping-and-chords).

```json
[
  "Application", "Power"
]
```

#### Commands and volume

```json
[
  "Execute", "Help", "Menu", "Select", "Stop", "Again", "Undo", "Cut",
  "Copy", "Paste", "Find", "Mute", "VolumeUp", "VolumeDown"
]
```

#### Extended editing keys

```json
[
  "AltErase", "SysReq", "Cancel", "Clear", "Prior", "Separator", "Out",
  "Oper", "Clear / Again", "CrSel", "ExSel"
]
```

#### Extended keypad and currency

```json
[
  "Keypad 00", "Keypad 000", "ThousandsSeparator", "DecimalSeparator",
  "CurrencyUnit", "CurrencySubUnit", "Keypad (", "Keypad )", "Keypad {",
  "Keypad }", "Keypad Tab", "Keypad Backspace", "Keypad A", "Keypad B",
  "Keypad C", "Keypad D", "Keypad E", "Keypad F", "Keypad XOR", "Keypad ^",
  "Keypad %", "Keypad <", "Keypad >", "Keypad &", "Keypad &&", "Keypad |",
  "Keypad ||", "Keypad :", "Keypad #", "Keypad Space", "Keypad @",
  "Keypad !", "Keypad MemStore", "Keypad MemRecall", "Keypad MemClear",
  "Keypad MemAdd", "Keypad MemSubtract", "Keypad MemMultiply",
  "Keypad MemDivide", "Keypad +/-", "Keypad Clear", "Keypad ClearEntry",
  "Keypad Binary", "Keypad Octal", "Keypad Decimal", "Keypad Hexadecimal"
]
```

#### Media, browser, device and phone controls

```json
[
  "AudioNext", "AudioPrev", "AudioStop", "AudioPlay", "AudioMute",
  "MediaSelect", "WWW", "Mail", "Calculator", "Computer", "AC Search",
  "AC Home", "AC Back", "AC Forward", "AC Stop", "AC Refresh",
  "AC Bookmarks", "BrightnessDown", "BrightnessUp", "DisplaySwitch",
  "KBDIllumToggle", "KBDIllumDown", "KBDIllumUp", "Eject", "Sleep", "App1",
  "App2", "AudioRewind", "AudioFastForward", "SoftLeft", "SoftRight",
  "Call", "EndCall"
]
```

## Remapping and chords

Use a tuple for alternatives and read the modifier and action separately for chords. To detect Ctrl + S, hold Ctrl and tap S. A binding such as `"Ctrl+S"` is not a key name. The following functions run after `start()`. An invalid custom binding falls back to its default.

```python
import tre

def binding(name, default):
    if isinstance(name, str):
        try:
            tre.keyPressed(name)
        except ValueError:
            pass
        else:
            return name
    return default

def context_menu_key():
    return binding("Application", binding("Menu", "F10"))

def read_actions(jump_key):
    ctrl = tre.keyDown("Left Ctrl") or tre.keyDown("Right Ctrl")
    return {
        "save": ctrl and tre.keyPressed("S"),
        "jump": tre.keyPressed(jump_key),
        "forward": any(tre.keyDown(k) for k in ("W", "Up")),
    }
```

For the context menu, call `menu = context_menu_key()` after `tre.start()`, then use `tre.keyPressed(menu) or tre.keyPressed("F10")` in the loop. A recognized name only means the spelling is valid. For a customizable jump key use `jump = binding(settings.get("jump"), "Space")`. Inside the loop call `read_actions(jump)`. A menu that needs key release can store `was_down` and test `was_down and not down` once per frame. Clear cached states when changing windows or scenes.

## Mouse

`mouseBTDown(button)` and `mouseBTPressed(button)` follow the same held/press distinction. The number is an integer. Boolean values and numbers outside 1–5 are invalid. Mouse names allow surrounding whitespace, ignore case and accept a trailing `" button"`.

| Primary | Middle / wheel | Secondary | Extra 1 | Extra 2 |
| --- | --- | --- | --- | --- |
| `"left"` or `1` | `"middle"` or `2` | `"right"` or `3` | `"x1"` or `4` | `"x2"` or `5` |

| Read or change | Result |
| --- | --- |
| `mousePos()` | Accumulated relative `(dx, dy)` from the latest poll. For camera look, multiply by degrees per unit of movement. The movement already spans the frame. |
| `mousePosXY()` | Absolute `(x, y)` in the internal HUD grid. Top left is `(0, 0)`. Coordinates in black bars can be outside `resolution()`. A locked pointer reports the center. |
| `mouseScroll()` | Accumulated horizontal and vertical wheel deltas. Returns `(0, 0)` when idle. |
| `setMouseGrab(True)` | Confine a visible cursor to the window, leaving relative mode and center lock. |
| `setMouseCap(True)` | Capture relative motion for camera look. `setMouseCap(False)` releases capture and clears center lock. |
| `setMouseLock(True)` | Keep the pointer centered. Combine with capture for continuous movement. Release with `setMouseLock(False, restore=True)` to request the prior position where supported. |

For mouse look, enable capture once, then run `dx, dy = tre.mousePos()` and `tre.camera.rotate(yaw=dx * 0.12, pitch=dy * 0.12)` each frame. Use `mouseCap()`, `mouseGrab()` and `mouseLock()` to read current modes. On Wayland, center locking can use relative capture with a logical center. Headless contexts cannot capture a real pointer.

## Controllers

Call `controllers()` after startup to initialize discovery. It returns `[(instance_id, name), ...]`. Use the returned ID, not a list position. Devices can disappear after a poll. Re-enumerate on disconnect. An invalid ID or button can raise `ValueError`.

| Control | Accepted SDL controller names |
| --- | --- |
| Face buttons | `a`, `b`, `x`, `y` |
| D-pad | `dpup`, `dpdown`, `dpleft`, `dpright` |
| Center | `back`, `guide`, `start` |
| Shoulder and stick clicks | `leftshoulder`, `rightshoulder`, `leftstick`, `rightstick` |
| Optional controls | `misc1`, `paddle1`, `paddle2`, `paddle3`, `paddle4`, `touchpad` |
| Stick axes | `leftx`, `lefty`, `rightx`, `righty` in −1 to 1 |
| Trigger axes | `lefttrigger`, `righttrigger` in 0 to 1 |

Read triggers with `controllerAxis`. Use `controllerDown` for a held button and `controllerPressed` for a fresh press. Button names follow SDL mappings, so the south face button often maps to `a` even on a controller with different labels. A controller must expose an SDL mapping. For rumble, `controllerRumble(pad, 0.4, 0.2, 150)` requests low/high intensity in 0–1 for 150 **milliseconds**. Check its Boolean result.

```python
import math
import tre

def stick_and_jump():
    pads = tre.controllers()
    if not pads:
        return 0.0, 0.0, False
    pad = pads[0][0]
    try:
        x = tre.controllerAxis(pad, "leftx")
        y = tre.controllerAxis(pad, "lefty")
        jump = tre.controllerPressed(pad, "a")
    except ValueError:
        return 0.0, 0.0, False
    length = math.hypot(x, y)
    dead = 0.18
    if length <= dead:
        return 0.0, 0.0, jump
    scale = (min(length, 1.0) - dead) / ((1.0 - dead) * length)
    return x * scale, y * scale, jump
```

## Touch and sensors

- `touchPoints()` returns `(device_id, finger_id, x, y, pressure)` rows for the selected window. Identify a finger by the first two values. X and Y are normalized to the window. When the image fills it, multiply by `resolution()`. With letterboxing, subtract the viewport origin in window coordinates, then scale by the viewport size. Reject touches in the bars.
- `touchGestures()` reports `(device_id, center_x, center_y, dx, dy, pinch_scale, rotation_degrees)`. Exactly two fingers from the same device must persist between polls. The first frame, a replacement finger or a third finger produces no gesture for that device. A scale of 1 is unchanged, above 1 means fingers spread apart. Positive rotation is clockwise.
- `deviceSensors()` reports `(id, type, name)` rows. Enable an available device with `setSensor(id, True)` before `sensorData(id)`. Disable it when done.
- `controllerSensors(pad)` lists supported types. Use `setControllerSensor(pad, kind, True)` before `controllerSensorData(pad, kind)`. Types are `"accelerometer"` and `"gyroscope"`. Both APIs return XYZ samples. Supply a fallback on devices without sensors.

[All API calls](../REFERENCE.md) · [Compatibility guide](../tools/COMPATIBILITY.md)
