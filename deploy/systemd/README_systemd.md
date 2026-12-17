# systemd

## Navigazione per l’IA

Per l’avvio su richiesta leggi [terminator-rover.socket](terminator-rover.socket) e [terminator-rover.service](terminator-rover.service). Per la raccolta WitMotion consulta [terminator-witmotion.service](terminator-witmotion.service).

[Indice della cartella superiore](../README_deploy.md).

## Inventario della cartella

### File

- [terminator-rover.service](terminator-rover.service)
- [terminator-rover.socket](terminator-rover.socket)
- [terminator-telemetro.service](terminator-telemetro.service) · Percorsi HTTPS del telemetro all'avvio
- [install-telemetro.sh](install-telemetro.sh) · [Installazione sul Raspberry](../../docs/telemetro-lidar.md)
- [terminator-video-webrtc.socket](terminator-video-webrtc.socket) · Ingresso locale su richiesta per la prova WebRTC
- [terminator-video-webrtc.service](terminator-video-webrtc.service) · Proxy verso MediaMTX
- [terminator-mediamtx.service](terminator-mediamtx.service) · Server WebRTC con encoder software
- [terminator-witmotion.service](terminator-witmotion.service)
- [test-rover-socket.sh](test-rover-socket.sh)
