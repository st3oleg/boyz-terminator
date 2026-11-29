#!/usr/bin/env bash
set -euo pipefail

socket=terminator-rover.socket
service=terminator-rover.service
rover_ip=${1:-100.73.187.83}

fail() {
    printf 'ERRORE: %s\n' "$1" >&2
    exit 1
}

enabled=$(systemctl is-enabled "$socket" 2>/dev/null || true)
[[ "$enabled" == enabled ]] || fail "$socket non abilitato in modo persistente (${enabled:-sconosciuto})."

state=$(systemctl show "$socket" --property=SubState --value)
[[ "$state" == listening ]] || fail "$socket in stato '$state'. Esegui il test subito dopo il riavvio, prima di aprire la plancia o avviare il socket a mano."

state=$(systemctl show "$service" --property=ActiveState --value)
[[ "$state" == inactive ]] || fail "$service in stato '$state'. Chiudi le pagine del Rover e riprova dopo un riavvio."

code=$(curl --silent --show-error --head --max-time 30 --output /dev/null \
    --write-out '%{http_code}' "http://$rover_ip:8080/healthz") ||
    fail "Nessuna risposta HTTP da $rover_ip:8080/healthz."
[[ "$code" == 200 ]] || fail "/healthz ha restituito HTTP $code."

state=$(systemctl show "$service" --property=ActiveState --value)
[[ "$state" == active ]] || fail "$service in stato '$state' dopo la richiesta."

printf 'OK: socket in ascolto, servizio avviato dalla richiesta e /healthz HTTP 200.\n'
