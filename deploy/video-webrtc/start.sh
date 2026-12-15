#!/usr/bin/env bash
set -euo pipefail

cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

mediamtx=${MEDIA_MTX_BIN:-mediamtx}
if ! command -v "$mediamtx" >/dev/null; then
    echo 'MediaMTX non trovato nel PATH.' >&2
    exit 1
fi

tail_ip=$(tailscale ip -4)
if [[ ! "$tail_ip" =~ ^100\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo 'Indirizzo IPv4 Tailscale del Rover non disponibile.' >&2
    exit 1
fi

export MTX_WEBRTCLOCALUDPADDRESS="$tail_ip:8189"
export MTX_WEBRTCADDITIONALHOSTS="$tail_ip"
bash ./usb1-gstreamer.sh check
exec "$mediamtx" ./mediamtx.yml
