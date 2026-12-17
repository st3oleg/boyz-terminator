#!/bin/bash
set -euo pipefail

cd -- "$(dirname -- "$0")"
if [[ ! -x /usr/bin/tailscale ]]; then
    echo "Manca /usr/bin/tailscale. Controlla l'installazione di Tailscale." >&2
    exit 1
fi
if [[ "$(findmnt -T /etc/systemd/system -n -o FSTYPE)" == overlay ]]; then
    echo "Overlay attivo su /etc. Installa sul filesystem persistente per conservare la configurazione al riavvio." >&2
fi
systemctl cat terminator-rover.socket >/dev/null
sudo install -o root -g root -m 0644 terminator-telemetro.service /etc/systemd/system/terminator-telemetro.service
sudo systemctl daemon-reload
sudo systemctl enable --now tailscaled.service terminator-rover.socket
sudo systemctl enable terminator-telemetro.service
sudo systemctl restart terminator-telemetro.service
systemctl is-active terminator-rover.socket terminator-telemetro.service
sudo /usr/bin/tailscale serve status
