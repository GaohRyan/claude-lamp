#!/usr/bin/env bash
# Moonside LED hook for Claude Code.
# Usage: moonside_hook.sh <working|idle|input|error|off>
# Always exits 0 to never block Claude.

set -e

STATE="${1:-idle}"
PID_FILE="/tmp/moonside_daemon.pid"
STATE_FILE="/tmp/moonside_state"
DAEMON="$(cd "$(dirname "$0")" && pwd)/moonside_daemon.py"

# 1. Write desired state
printf '%s' "$STATE" > "$STATE_FILE"

# 2. If daemon is alive, nothing more to do
if [ -f "$PID_FILE" ]; then
    pid=$(cat "$PID_FILE" 2>/dev/null)
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
        exit 0
    fi
    rm -f "$PID_FILE"
fi

# 3. Auto-detect python with bleak
PYTHON=""
for candidate in \
    python3 \
    "$(dirname "$0")/venv/bin/python3" \
    /opt/homebrew/bin/python3 \
    /usr/bin/python3 \
    "${CONDA_PREFIX:+$CONDA_PREFIX/bin/python3}" \
    "$HOME/miniconda3/bin/python3" \
    "$HOME/anaconda3/bin/python3"; do
    [ -n "$candidate" ] || continue
    if "$candidate" -c "import bleak" 2>/dev/null; then
        PYTHON="$candidate"
        break
    fi
done

if [ -z "$PYTHON" ]; then
    echo "[moonside] No python with bleak found, skipping" >> /tmp/moonside_daemon.log
    exit 0
fi

# 4. Launch daemon
nohup "$PYTHON" "$DAEMON" >> /tmp/moonside_daemon.log 2>&1 &
echo $! > "$PID_FILE"

exit 0
