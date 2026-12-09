#!/usr/bin/env bash
# Local build in the official ZMK docker image. Output: firmware/*.uf2
#
# The west workspace (ZMK + Zephyr sources, several GB) is kept outside the
# repo in $ZMK_WS so it is downloaded only once.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
WS="${ZMK_WS:-$HOME/.cache/zmk-split75-ws}"
IMAGE="zmkfirmware/zmk-build-arm:stable"
BOARD="nice_nano//zmk"

mkdir -p "$WS" "$REPO/firmware"

docker run --rm --network host \
    -v "$WS":/ws -v "$REPO":/repo:ro -v "$REPO/firmware":/out \
    -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    -w /ws "$IMAGE" bash -euo pipefail -c '
        rm -rf /ws/config && cp -r /repo/config /ws/config
        [ -d .west ] || west init -l config
        west update --fetch-opt=--filter=tree:0
        west zephyr-export

        build() {  # name shield [extra west args...] -- [extra cmake args...]
            local name=$1 shield=$2; shift 2
            local west_args=() ; while [ $# -gt 0 ] && [ "$1" != "--" ]; do west_args+=("$1"); shift; done
            [ $# -gt 0 ] && shift
            west build -s zmk/app -d "build/$name" -b "'"$BOARD"'" "${west_args[@]}" -- \
                -DSHIELD="$shield" -DZMK_CONFIG=/ws/config -DZMK_EXTRA_MODULES=/repo "$@"
            cp "build/$name/zephyr/zmk.uf2" "/out/$name.uf2"
        }

        build split75_left  split75_left
        build split75_right split75_right -S studio-rpc-usb-uart -- -DCONFIG_ZMK_STUDIO=y
        build settings_reset settings_reset
        chown -R "$HOST_UID:$HOST_GID" /out /ws/build /ws/config
    '

ls -l "$REPO/firmware"
