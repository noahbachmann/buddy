#!/usr/bin/env bash
# Deploy Buddy to the Pi: sync sources, Release build on the Pi, install, (re)start services.
#
# Usage: deploy/deploy.sh [--setup] [--firmware[=board,…]] [service ...]
#   --setup     run deploy/pi/setup.sh on the Pi first (asks for your sudo password)
#   --firmware  build the Pico firmware on the Pi and flash the boards; alone: no services. Boards: motion
#               (firmware/pico-motion, D17), hand, deck (firmware/pico-dispenser per role, D24). Bare: every board
#               that's connected (its /dev/buddy-pico or /dev/rift-*-disp link). A board in BOOTSEL or with other firmware has no link yet:
#               name it, alone (picotool then flashes the only Pico it finds).
#   service     e.g. "ears"; default: all services in SERVICES (off ones like screener only when named)
#
# Env: BUDDY_HOST (default "buddy", the alias from ~/.ssh/config)
set -euo pipefail

HOST="${BUDDY_HOST:-buddy}"
# screener: off for now (Dev, 2026-11-28), unit disabled on the Pi; deploy only when named. farmer (#101): its
# BUDDY_FARMER_MODE defaults to off (never touches the phone). phone (#122): read-only, the panel's Phone tab
SERVICES=(ears brain spotify hue web voice motion speakers table messenger game system farmer phone)
ROOT="$(cd "$(dirname "$0")/.." && pwd)"   # project root = parent of deploy/

setup=false
firmware=false
boards=""
while [[ "${1:-}" == --* ]]; do
    case "$1" in
        --setup) setup=true ;;
        --firmware) firmware=true ;;
        --firmware=*)
            firmware=true
            boards="${1#--firmware=}"
            for b in ${boards//,/ }; do
                [[ "$b" =~ ^(motion|hand|deck)$ ]] || { echo "unknown board $b (motion, hand, deck)" >&2; exit 2; }
            done
            ;;
        *) echo "unknown option $1" >&2; exit 2 ;;
    esac
    shift
done
services=("$@")
if [[ ${#services[@]} -eq 0 ]] && ! $firmware; then services=("${SERVICES[@]}"); fi

"$ROOT/deploy/sync.sh"

if $setup; then
    ssh -t "$HOST" 'bash ~/buddy/src/deploy/pi/setup.sh'
fi

if $firmware; then
    echo "→ firmware: build, flash"
    # -f: reboots a running firmware into the bootloader (USB reset interface); a Pico already in BOOTSEL works too.
    # -x: start the new firmware. --ser: the board behind the link when several Picos are plugged in. First configure
    # downloads the SDK + TinyUSB into each build dir.
    ssh "$HOST" bash -s -- "$boards" <<'REMOTE'
set -euo pipefail
cd ~/buddy
named="${1//,/ }"
flashed=0
for b in ${named:-motion hand deck}; do
    if [[ "$b" == motion ]]; then
        src=src/firmware/pico-motion; build=build-pico; uf2=buddy-motion.uf2; dev=/dev/buddy-pico; role=()
    else
        src=src/firmware/pico-dispenser; build="build-dispenser-$b"; uf2="buddy-dispenser-$b.uf2"; dev="/dev/rift-$b-disp"
        role=(-DROLE="$b")
    fi
    if [[ -z "$named" && ! -e "$dev" ]]; then
        echo "  $b: $dev not there, skipped"
        continue
    fi
    cmake -S "$src" -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release "${role[@]}" > /dev/null
    cmake --build "$build"
    select=()
    if [[ -e "$dev" ]]; then
        ser="$(udevadm info -q property -n "$dev" | sed -n 's/^ID_SERIAL_SHORT=//p')"
        [[ -n "$ser" ]] && select=(--ser "$ser")
    fi
    /opt/picotool/bin/picotool load -x -f "${select[@]}" "$build/$uf2"
    echo "  ✓ $b flashed"
    flashed=$((flashed + 1))
done
[[ $flashed -gt 0 ]] || { echo "no board connected: name one (--firmware=hand) to flash a Pico in BOOTSEL"; exit 1; }
REMOTE
    [[ ${#services[@]} -gt 0 ]] || { echo "✓ firmware flashed. Check: ssh buddy ls -l /dev/buddy-pico /dev/rift-*"; exit 0; }
fi

echo "→ build, install, restart: ${services[*]}"
ssh "$HOST" bash -s -- "${services[@]}" <<'REMOTE'
set -euo pipefail
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
cd ~/buddy

# C++ services: a CMake target and install component each. Python services (pyproject.toml, D15): a package
# in the uv workspace, installed into ~/buddy/venv; its console script is linked into ~/buddy/bin like a binary.
# A Python service with a CMakeLists.txt (farmer: its phone helper) is both.
cpp=()
py=()
units=()
for s in "$@"; do
    [[ -f "src/services/$s/pyproject.toml" ]] && py+=("$s")
    [[ -f "src/services/$s/CMakeLists.txt" ]] && cpp+=("$s")
    units+=("buddy@$s")
done
if [[ ${#cpp[@]} -gt 0 ]]; then
    cmake -S src -B build-release -G Ninja \
        -DCMAKE_BUILD_TYPE=Release -DBUDDY_TESTS=OFF \
        -DCMAKE_CXX_COMPILER_LAUNCHER=ccache \
        -DCMAKE_INSTALL_PREFIX="$HOME/buddy" > /dev/null
    cmake --build build-release --target "${cpp[@]/#/buddy-}"
fi

# Stop before install: overwriting a running binary fails ("Text file busy"). Install only the services
# being deployed, so other services keep running their current version.
[[ ${#units[@]} -eq 0 ]] || systemctl --user stop "${units[@]}" 2>/dev/null || true
for s in "${cpp[@]}"; do cmake --install build-release --component "$s" > /dev/null; done
for s in "${py[@]}"; do
    # --inexact: keep the other Python services' packages in the shared venv. System Python (Debian), no downloads.
    UV_PROJECT_ENVIRONMENT=~/buddy/venv UV_PYTHON_PREFERENCE=only-system \
        ~/.local/bin/uv sync --project src --frozen --no-dev --inexact --package "buddy-$s" --quiet
    ln -sfn ~/buddy/venv/bin/"buddy-$s" ~/buddy/bin/"buddy-$s"
done
[[ ${#units[@]} -gt 0 ]] || exit 0
install -m 644 src/deploy/config/systemd/buddy@.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --quiet "${units[@]}"
# Type=notify: start returns once every service has loaded its models (READY=1), or fails.
systemctl --user start "${units[@]}" || true

failed=0
for u in "${units[@]}"; do
    state="$(systemctl --user is-active "$u" || true)"
    printf '  %-16s %s\n' "$u" "$state"
    [[ "$state" == active ]] || failed=1
done
exit "$failed"
REMOTE
echo "✓ deployed. Logs: deploy/logs.sh <service>, health: deploy/status.sh"
