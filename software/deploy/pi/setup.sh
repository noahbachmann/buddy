#!/usr/bin/env bash
# Pi setup for Buddy. Runs ON the Pi; `deploy/deploy.sh --setup` calls it for you. Idempotent: run it again
# after pulling changes to deploy/.
#
# Usage: setup.sh [step ...]     no step = all, in this order:
#   packages     apt build tools and libraries
#   onnxruntime  Microsoft's prebuilt ONNX Runtime → /opt/onnxruntime (D9)
#   libpiper     Piper TTS library built from source → /opt/libpiper (D12)
#   uv           Python package manager → ~/.local/bin/uv, for Python services (D15)
#   pico         Pico 2 firmware toolchain: ARM GCC, picotool → /opt/picotool, udev rules (D17)
#   audio        PipeWire sinks buddy_music/buddy_voice, WirePlumber Bluetooth for the Nests (D20)
#   mosquitto    MQTT broker, localhost only (D2)
#   session      lingering: user services start at boot without a login (D7)
#   system       persistent journal (50 MB cap), Wi-Fi power save off
#   config       ~/buddy folders, buddy.env from the example
#   soloist      Spotify Connect device "Buddy" (Spotify Soloist, sandboxed), weekly update timer (D20)
#   models       deploy/pi/fetch-models.sh: what buddy.env names
#   cards        deploy/pi/fetch-cards.sh: Riftbound card data for game (D21); re-run for new sets
#   farmer       scrcpy server jar → ~/buddy/share/farmer: the farmer's screen stream (#103)
#   check        warns about keys in buddy.env that no service reads (typos, removed settings)
set -euo pipefail
cd "$(dirname "$0")"
CONFIG=../config

# Pinned versions. Bump here, run `setup.sh <step>`, then deploy (services link against /opt).
ORT_VERSION=1.30.0
ORT_SHA256=e16a27a8ed330bbc698df7330b0cf56e722f354e3bcc92118682c74ef3c3e3da  # onnxruntime-linux-aarch64 tarball
PIPER_VERSION=1.8.0
PIPER_BUILD="$PIPER_VERSION-buddy1"  # -buddy1: patched thread count, see step_libpiper
PIPER_SHA256=0a22987a6157f14e2fb7cf4aa702b547467fd0448bea9f233abd503c3ff4a0e1  # source tarball
UV_VERSION=0.12.24
UV_SHA256=5231be65f496304623895dacdbf1de8504fec90303684bdf05805aa34414dd21  # uv-aarch64-unknown-linux-gnu tarball
PICOTOOL_VERSION=2.3.1
PICOTOOL_SHA256=07946d294ab5c474b610660c53c5d94216e4ab13555de075ed521f98afc4f44c  # source tarball
PICO_SDK_VERSION=2.3.1  # keep = the tag firmware/pico-motion fetches
PICO_SDK_SHA256=38d315b7091985134721cd3bb6a9656f0ef8462ec8dc7b62d5886bc7a9d275a2  # source tarball
SCRCPY_VERSION=5.0.1  # the farmer reads it from the jar's name (server and client versions must match)
SCRCPY_SHA256=764eb6f79811d5211fe9df341120882ba9994c7a61b897d7bf3fb662e53bc536  # scrcpy-server-v5.0.1

step_packages() {
    sudo apt-get update
    sudo apt-get install -y \
        build-essential cmake ninja-build gdb rsync git ccache pkg-config \
        mosquitto mosquitto-clients \
        libpaho-mqtt-dev libpaho-mqttpp-dev libssl-dev nlohmann-json3-dev \
        libasound2-dev libcurl4-openssl-dev libgtest-dev curl patchelf \
        bluez libspa-0.2-bluetooth pulseaudio-utils adb
}

# Not Debian's libonnxruntime-dev: it prints ~570 "Schema error" lines on every start (see third_party/).
step_onnxruntime() {
    [[ "$(uname -m)" == aarch64 ]] || { echo "expected aarch64, got $(uname -m)" >&2; exit 1; }
    if [[ ! -f "/opt/onnxruntime-$ORT_VERSION/lib/libonnxruntime.so" ]]; then
        local tmp
        tmp="$(mktemp -d)"
        curl -fL --progress-bar -o "$tmp/ort.tgz" \
            "https://github.com/microsoft/onnxruntime/releases/download/v$ORT_VERSION/onnxruntime-linux-aarch64-$ORT_VERSION.tgz"
        echo "$ORT_SHA256  $tmp/ort.tgz" | sha256sum -c --quiet
        sudo tar xzf "$tmp/ort.tgz" -C /opt
        sudo mv "/opt/onnxruntime-linux-aarch64-$ORT_VERSION" "/opt/onnxruntime-$ORT_VERSION"
        rm -rf "$tmp"
    fi
    sudo ln -sfn "/opt/onnxruntime-$ORT_VERSION" /opt/onnxruntime
    echo "  ✓ onnxruntime $ORT_VERSION"
}

# Piper's C/C++ library, built against the ONNX Runtime above. Its build also downloads and compiles espeak-ng
# (phonemes) via git: several minutes on the Pi. Patched: libpiper hard-codes 1 ONNX thread; ours reads
# PIPER_INTRA_OP_THREADS (buddy-voice sets it from BUDDY_VOICE_THREADS; 3 threads: first audio ~830 → ~450 ms).
step_libpiper() {
    if [[ ! -f "/opt/libpiper-$PIPER_BUILD/lib/libpiper.so" ]]; then
        local tmp src
        tmp="$(mktemp -d)"
        curl -fL --progress-bar -o "$tmp/piper.tgz" \
            "https://github.com/OHF-Voice/piper1-gpl/archive/refs/tags/v$PIPER_VERSION.tar.gz"
        echo "$PIPER_SHA256  $tmp/piper.tgz" | sha256sum -c --quiet
        tar xzf "$tmp/piper.tgz" -C "$tmp"
        src="$tmp/piper1-gpl-$PIPER_VERSION/libpiper/src/piper.cpp"
        sed -i 's|SetIntraOpNumThreads(1);|SetIntraOpNumThreads(getenv("PIPER_INTRA_OP_THREADS") ? atoi(getenv("PIPER_INTRA_OP_THREADS")) : 1);|' "$src"
        grep -q PIPER_INTRA_OP_THREADS "$src" || { echo "libpiper patch didn't apply (source changed?)" >&2; exit 1; }
        # DISABLE_FIND_PACKAGE: find_package(onnxruntime) would pick up the release's broken CMake config
        # (points at lib64/, see third_party/). Skipped, libpiper uses ONNXRUNTIME_DIR directly.
        cmake -S "$tmp/piper1-gpl-$PIPER_VERSION/libpiper" -B "$tmp/build" -G Ninja \
            -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_DISABLE_FIND_PACKAGE_onnxruntime=ON \
            -DONNXRUNTIME_DIR=/opt/onnxruntime \
            -DCMAKE_INSTALL_PREFIX="/opt/libpiper-$PIPER_BUILD" > /dev/null
        cmake --build "$tmp/build"
        sudo cmake --install "$tmp/build" > /dev/null
        rm -rf "$tmp"
    fi
    sudo ln -sfn "/opt/libpiper-$PIPER_BUILD" /opt/libpiper
    # Installed without a RUNPATH, so it can't find libonnxruntime.so.1 (an executable's RUNPATH doesn't cover its
    # libraries' dependencies). $ORIGIN also covers libs next to it.
    sudo patchelf --set-rpath '$ORIGIN:/opt/onnxruntime/lib' "/opt/libpiper-$PIPER_BUILD/lib/libpiper.so"
    echo "  ✓ libpiper $PIPER_BUILD"
}

# Per user, no sudo. deploy.sh calls it by full path (~/.local/bin isn't on PATH in non-login ssh sessions).
step_uv() {
    if [[ "$(~/.local/bin/uv --version 2>/dev/null)" != "uv $UV_VERSION "* ]]; then
        local tmp
        tmp="$(mktemp -d)"
        curl -fL --progress-bar -o "$tmp/uv.tgz" \
            "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-unknown-linux-gnu.tar.gz"
        echo "$UV_SHA256  $tmp/uv.tgz" | sha256sum -c --quiet
        tar xzf "$tmp/uv.tgz" -C "$tmp"
        mkdir -p ~/.local/bin
        install -m 755 "$tmp/uv-aarch64-unknown-linux-gnu/uv" "$tmp/uv-aarch64-unknown-linux-gnu/uvx" ~/.local/bin/
        rm -rf "$tmp"
    fi
    echo "  ✓ uv $UV_VERSION"
}

# Firmware toolchain for the Pico 2 (D17). picotool from source: Debian's 2.1.1 is older than the SDK, which needs
# it for the UF2 and to flash. Its build only needs the SDK's headers (tarball, no submodules); the firmware fetches
# its own SDK. No mbedtls submodule → no signing/hashing (unused). udev: picotool's rules (BOOTSEL access via plugdev,
# no sudo) + /dev/buddy-pico.
step_pico() {
    sudo apt-get update
    sudo apt-get install -y gcc-arm-none-eabi libnewlib-arm-none-eabi libstdc++-arm-none-eabi-newlib \
        libusb-1.0-0-dev picocom
    local prefix="/opt/picotool-$PICOTOOL_VERSION"
    if [[ ! -x "$prefix/bin/picotool" ]]; then
        local tmp
        tmp="$(mktemp -d)"
        curl -fL --progress-bar -o "$tmp/picotool.tgz" \
            "https://github.com/raspberrypi/picotool/archive/refs/tags/$PICOTOOL_VERSION.tar.gz"
        curl -fL --progress-bar -o "$tmp/sdk.tgz" \
            "https://github.com/raspberrypi/pico-sdk/archive/refs/tags/$PICO_SDK_VERSION.tar.gz"
        echo "$PICOTOOL_SHA256  $tmp/picotool.tgz" | sha256sum -c --quiet
        echo "$PICO_SDK_SHA256  $tmp/sdk.tgz" | sha256sum -c --quiet
        tar xzf "$tmp/picotool.tgz" -C "$tmp"
        tar xzf "$tmp/sdk.tgz" -C "$tmp"
        cmake -S "$tmp/picotool-$PICOTOOL_VERSION" -B "$tmp/build" -G Ninja \
            -DCMAKE_BUILD_TYPE=Release \
            -DPICO_SDK_PATH="$tmp/pico-sdk-$PICO_SDK_VERSION" \
            -DCMAKE_INSTALL_PREFIX="$prefix" > /dev/null
        cmake --build "$tmp/build"
        sudo cmake --install "$tmp/build" > /dev/null
        sudo install -m 644 "$tmp/picotool-$PICOTOOL_VERSION/udev/60-picotool.rules" "$prefix/"
        rm -rf "$tmp"
    fi
    sudo ln -sfn "$prefix" /opt/picotool
    sudo ln -sfn /opt/picotool/bin/picotool /usr/local/bin/picotool
    sudo install -m 644 /opt/picotool/60-picotool.rules "$CONFIG/udev/60-buddy-pico.rules" /etc/udev/rules.d/
    sudo udevadm control --reload
    sudo udevadm trigger --subsystem-match=usb --subsystem-match=tty
    id -nG | grep -qw plugdev || echo "  ⚠ $USER is not in plugdev: picotool needs sudo (sudo usermod -aG plugdev $USER)"
    id -nG | grep -qw dialout || echo "  ⚠ $USER is not in dialout: no access to /dev/buddy-pico (sudo usermod -aG dialout $USER)"
    echo "  ✓ arm-none-eabi-gcc $(arm-none-eabi-gcc -dumpversion), picotool $PICOTOOL_VERSION"
}

# Two virtual sinks (music, voice) that the speakers service routes, and WirePlumber's Bluetooth monitor for the
# Nests (D20). PipeWire only reads its config at start: restart it when a file changed. That briefly cuts all
# audio streams; ears and voice reopen their devices by themselves. Also removes the files of the echo-cancellation
# setup (until 2026-10-28, D13).
step_audio() {
    local pw=~/.config/pipewire/pipewire.conf.d wp=~/.config/wireplumber/wireplumber.conf.d changed=0
    mkdir -p "$pw" "$wp"
    if [[ -e "$wp/buddy-alsa.conf" ]]; then rm -f "$wp/buddy-alsa.conf"; changed=1; fi
    cmp -s "$CONFIG/pipewire/buddy-audio.conf" "$pw/buddy-audio.conf" \
        || { install -m 644 "$CONFIG/pipewire/buddy-audio.conf" "$pw/"; changed=1; }
    cmp -s "$CONFIG/wireplumber/buddy-bluetooth.conf" "$wp/buddy-bluetooth.conf" \
        || { install -m 644 "$CONFIG/wireplumber/buddy-bluetooth.conf" "$wp/"; changed=1; }
    if [[ $changed -eq 0 ]]; then
        echo "  ✓ PipeWire config unchanged"
        return
    fi
    systemctl --user restart pipewire pipewire-pulse wireplumber
    echo "  ✓ PipeWire config installed, PipeWire restarted"
}

step_mosquitto() {
    sudo systemctl enable --now mosquitto
}

step_session() {
    sudo loginctl enable-linger "$USER"
}

# Journal kept across reboots, Wi-Fi power save off: both from Wi-Fi drops whose log a reboot had wiped.
step_system() {
    sudo install -D -m 644 "$CONFIG/journald/buddy-persistent.conf" /etc/systemd/journald.conf.d/buddy-persistent.conf
    sudo mkdir -p /var/log/journal
    sudo systemd-tmpfiles --create --prefix /var/log/journal
    sudo systemctl restart systemd-journald
    sudo journalctl --flush
    sudo install -D -m 644 "$CONFIG/networkmanager/buddy-wifi-powersave.conf" \
        /etc/NetworkManager/conf.d/buddy-wifi-powersave.conf
    sudo nmcli general reload conf
    # NM applies powersave when a connection comes up; switch it off now too, no reconnect
    if [[ -d /sys/class/net/wlan0/wireless ]]; then sudo /usr/sbin/iw dev wlan0 set power_save off; fi
    echo "  ✓ journal persistent, Wi-Fi power save off"
}

step_config() {
    mkdir -p ~/buddy/dev ~/buddy/src ~/buddy/bin ~/buddy/config ~/buddy/models ~/.config/systemd/user
    if [[ ! -f ~/buddy/config/buddy.env ]]; then
        cp "$CONFIG/buddy.env.example" ~/buddy/config/buddy.env
        echo "  created ~/buddy/config/buddy.env: set BUDDY_SPOTIFY_CLIENT_ID and BUDDY_SPOTIFY_DEVICE"
    fi
    chmod 600 ~/buddy/config/buddy.env
}

# Spotify Connect device "Buddy" (D20): Soloist in ~/buddy/bin, kept current by a weekly timer, run sandboxed.
# Its key lives in soloist.env, not buddy.env (the sandbox hides everything else from it).
step_soloist() {
    bash ./soloist-update.sh
    mkdir -p ~/.local/share/soloist ~/.cache/soloist ~/.config/systemd/user  # the only folders the sandbox maps in
    if [[ ! -f ~/buddy/config/soloist.env ]]; then
        cp "$CONFIG/soloist.env.example" ~/buddy/config/soloist.env
        echo "  created ~/buddy/config/soloist.env: set SOLOIST_API_KEY"
    fi
    chmod 600 ~/buddy/config/soloist.env
    install -m 644 "$CONFIG/systemd/buddy-soloist.service" "$CONFIG/systemd/buddy-soloist-update.service" \
        "$CONFIG/systemd/buddy-soloist-update.timer" ~/.config/systemd/user/
    systemctl --user daemon-reload
    systemctl --user enable --now buddy-soloist-update.timer
    if grep -q '^SOLOIST_API_KEY=.' ~/buddy/config/soloist.env; then
        systemctl --user enable buddy-soloist
        systemctl --user restart buddy-soloist
        echo "  ✓ buddy-soloist running"
    else
        echo "  ⚠ SOLOIST_API_KEY is empty in ~/buddy/config/soloist.env: set it, then run setup.sh soloist again"
    fi
}

step_models() {
    bash ./fetch-models.sh
}

step_cards() {
    bash ./fetch-cards.sh
}

# Only the server: no scrcpy client, the farmer decodes its raw H.264 itself (PyAV). Pushed to the phone by the farmer.
step_farmer() {
    local dir=~/buddy/share/farmer jar
    jar="$dir/scrcpy-server-$SCRCPY_VERSION.jar"
    mkdir -p "$dir"
    if ! echo "$SCRCPY_SHA256  $jar" | sha256sum -c --quiet > /dev/null 2>&1; then
        curl -fL --progress-bar -o "$jar.tmp" \
            "https://github.com/Genymobile/scrcpy/releases/download/v$SCRCPY_VERSION/scrcpy-server-v$SCRCPY_VERSION"
        echo "$SCRCPY_SHA256  $jar.tmp" | sha256sum -c --quiet
        mv "$jar.tmp" "$jar"
    fi
    find "$dir" -name 'scrcpy-server-*.jar' ! -name "${jar##*/}" -delete   # one version: the farmer takes it
    echo "  ✓ scrcpy server $SCRCPY_VERSION"
}

step_check() {
    local key known
    known="$(grep -oE '\bBUDDY_[A-Z0-9_]+' "$CONFIG/buddy.env.example" | sort -u)"
    while IFS='=' read -r key _; do
        [[ "$key" =~ ^BUDDY_[A-Z0-9_]+$ ]] || continue
        grep -qx "$key" <<< "$known" || echo "  ⚠ buddy.env: $key is not a known setting (typo or removed?)"
    done < ~/buddy/config/buddy.env
    grep -q $'\r' ~/buddy/config/buddy.env \
        && printf '  ⚠ buddy.env has Windows line endings: works, but fix with: %s\n' "sed -i 's/\r\$//' ~/buddy/config/buddy.env"
    grep -q '^BUDDY_SPOTIFY_DEVICE=.' ~/buddy/config/buddy.env \
        || echo "  ⚠ buddy.env: BUDDY_SPOTIFY_DEVICE is not set (the music box's name in the Spotify app)"
    echo "  ✓ checked"
}

ALL=(packages onnxruntime libpiper uv pico audio mosquitto session system config soloist models cards farmer check)
steps=("$@")
[[ ${#steps[@]} -gt 0 ]] || steps=("${ALL[@]}")
for s in "${steps[@]}"; do
    declare -F "step_$s" > /dev/null || { echo "unknown step \"$s\", expected one of: ${ALL[*]}" >&2; exit 2; }
done
for s in "${steps[@]}"; do
    echo "→ $s"
    "step_$s"
done
echo "✓ setup done"
