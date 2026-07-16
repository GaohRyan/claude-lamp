# Claude Lamp

Control your [Moonside](https://moonside.design) LED lamp via BLE based on Claude Code's state. Your lamp becomes a physical status indicator — animated themes while Claude works, green when idle, purple when it needs your input.

> **Fork note** This is a Linux port of [**bobek-balinek/claude-lamp**](https://github.com/bobek-balinek/claude-lamp) by Bobby Bobak (original macOS/CoreBluetooth work). This fork adds BlueZ-based BLE support (tested on Ubuntu 24.04) and a red "error" state. All original copyright is retained — see [LICENSE](LICENSE) (MIT, © Bobby Bobak).

> **WARNING** Author takes no responsibility for the hardware issues that may arise from using this script. You run these scripts at your own risk.

**NOTE** The initial connection handshake with the lamp might take few seconds, please tail the daemon logs to check it all works fine.

## Demo

| State | Lamp | Trigger |
|---|---|---|
| **Working** | BEAT2 theme (white/navy) | Prompt submit, tool use |
| **Idle** | Solid sunset mango | Claude finishes responding, session start |
| **Needs input** | Solid purple | Permission request, plan approval, question, notification |
| **Error** | Pulsing red (BEAT2) | A tool call fails (`PostToolUseFailure`) |
| **Off** | LED off | Session end |

## Requirements

- macOS (BLE via CoreBluetooth) or Linux (BLE via BlueZ — tested on Ubuntu 24.04)
- Python 3.10+
- [bleak](https://github.com/hbldh/bleak) (`pip install bleak`)
- [Claude Code](https://docs.anthropic.com/en/docs/claude-code)
- A Moonside lamp (tested with Halo — should work with One, Aurora, Lighthouse etc.)

## Setup

### 1. Install bleak

macOS:

```sh
pip install bleak
```

Linux (Ubuntu 24.04): Python is externally managed (PEP 668), so either install the distro package or use a venv inside the hooks directory (the hook script auto-detects it):

```sh
sudo apt install python3-bleak
# — or —
mkdir -p ~/.claude/moonside_hooks
python3 -m venv ~/.claude/moonside_hooks/venv
~/.claude/moonside_hooks/venv/bin/pip install bleak
```

### 2. Copy scripts

```sh
mkdir -p ~/.claude/moonside_hooks
cp claude_hooks/moonside_hook.sh claude_hooks/moonside_daemon.py ~/.claude/moonside_hooks/
chmod +x ~/.claude/moonside_hooks/moonside_hook.sh
```

Putting them in `~/.claude/moonside_hooks/` means they work across all projects — no need to have `claude_hooks/` in every repo.

### 3. Install the hooks

Merge `claude_hooks/settings.json` into `~/.claude/settings.json`. The paths in the config use `$CLAUDE_PROJECT_DIR` — update them to point to `~/.claude/moonside_hooks/` instead:

```sh
sed 's|\$CLAUDE_PROJECT_DIR/claude_hooks|$HOME/.claude/moonside_hooks|g' \
  claude_hooks/settings.json
```

Use `$HOME`, not `~`: the paths sit inside double quotes in the JSON (`bash "…/moonside_hook.sh"`), and bash does **not** expand a leading `~` inside double quotes — the hook would fail with "No such file or directory". `$HOME` expands correctly inside double quotes.

Or just copy the JSON and replace the paths manually. The config hooks into `SessionStart`, `UserPromptSubmit`, `Stop`, `PreToolUse` (all tools), `PostToolUse`, `PostToolUseFailure`, `PermissionRequest`, `Notification`, and `SessionEnd`.

### 4. Restart Claude Code

Open a new Claude Code session. The daemon auto-discovers your lamp by name — no address configuration needed.

> **Multiple lamps?** Set `MOONSIDE_MAC` to pin a specific device. Run `python3 moonside_ble.py scan` to list devices. On macOS, addresses are UUIDs (not MAC addresses); on Linux they are real MAC addresses.

## Architecture

```
Claude Code hook event
  → moonside_hook.sh (writes state to /tmp/moonside_state, launches daemon if needed)
    → moonside_daemon.py (persistent BLE connection, reads state file every 200ms)
      → Moonside lamp via BLE (Nordic UART Service)
```

The daemon keeps a persistent BLE connection to avoid 2-5s reconnect latency on every hook event. It runs in the background and auto-exits after 30 minutes of idle or on `SessionEnd`.

### Files

| File | Purpose |
|---|---|
| `claude_hooks/moonside_hook.sh` | Shell hook called by Claude Code. Writes state, starts daemon if needed. Always exits 0. |
| `claude_hooks/moonside_daemon.py` | Background daemon with persistent BLE connection, state machine, and idle→working debounce. |
| `claude_hooks/settings.json` | Ready-to-use Claude Code hooks config. Copy/merge into `~/.claude/settings.json`. |
| `moonside_ble.py` | Standalone BLE controller for Moonside lamps. Usable directly from the command line. |

### Daemon lifecycle

- **PID file:** `/tmp/moonside_daemon.pid`
- **State file:** `/tmp/moonside_state`
- **Log file:** `/tmp/moonside_daemon.log`

## Standalone BLE controller

`moonside_ble.py` can be used independently of Claude Code:

```sh
python3 moonside_ble.py scan                     # find devices
python3 moonside_ble.py on                        # turn on
python3 moonside_ble.py off                       # turn off
python3 moonside_ble.py color 255 0 128           # set color
python3 moonside_ble.py color 255 0 128 --brightness 80
python3 moonside_ble.py theme rainbow3            # activate theme
python3 moonside_ble.py theme fire2 --colors 255,50,0
python3 moonside_ble.py raw "THEME.GRADIENT1.255,0,0,0,0,255"
python3 moonside_ble.py interactive               # REPL mode
```

## Troubleshooting

**Lamp not responding:**
```sh
# Check daemon log
cat /tmp/moonside_daemon.log

# Verify BLE connection works
python3 moonside_ble.py on
```

**Daemon stuck:**
```sh
kill "$(cat /tmp/moonside_daemon.pid)"
rm -f /tmp/moonside_daemon.pid /tmp/moonside_state
```

**bleak not found:**
The hook auto-detects python from `python3`, a `venv/` inside the hooks directory, `/opt/homebrew/bin/python3`, `/usr/bin/python3`, `$CONDA_PREFIX/bin/python3`, and `~/miniconda3` / `~/anaconda3`. Make sure one of them has bleak installed.

**Linux: BLE scan finds nothing / permission errors:**
```sh
# Bluetooth adapter must be powered on
bluetoothctl power on

# Adapter soft-blocked?
rfkill unblock bluetooth

# BlueZ service running?
systemctl status bluetooth
```
Desktop Ubuntu allows BLE scanning for logged-in users by default (polkit). If running headless, add your user to the `bluetooth` group or adjust the D-Bus policy.

## Default colors

| State | Visual |
|---|---|
| Working | BEAT2 theme (white + navy) |
| Idle | Solid sunset mango (255, 180, 50) |
| Input | Solid purple (200, 0, 255) |
| Error | Pulsing red BEAT2 (255, 0, 0) |

Colors are configured in `moonside_daemon.py`.

## Protocol

Moonside lamps use the Nordic UART Service (NUS) over BLE. Commands are ASCII text:

| Command | Format | Example |
|---|---|---|
| LED on/off | `LEDON` / `LEDOFF` | `LEDOFF` |
| Color (0-255) | `COLORRRRGGGBBB` | `COLOR000255000` |
| Brightness (0-120) | `BRIGHBBB` | `BRIGH060` |
| Theme | `THEME.NAME.R,G,B,...` | `THEME.FIRE2.255,50,0` |

## License

MIT

## Acknowledgments

- [Bobby Bobak (bobek-balinek)](https://github.com/bobek-balinek/claude-lamp) — original macOS `claude-lamp` this fork is based on
- [HomeAssistant](https://community.home-assistant.io/t/integrating-moonside-t1-lighthouse/473578/8)
- [TheGreyDiamond](https://thegreydiamond.de/blog/2022/10/10/reverse-engineering-moonside-lighthouse/)
