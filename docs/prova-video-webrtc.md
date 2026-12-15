# Prova video WebRTC della Emeet 1

## Obiettivo

Misurare la latenza da camera a schermo con **GStreamer e RTP/UDP** su una rete locale, poi confrontarla con **H.264 e WebRTC** nel browser. I 50 ms sono un obiettivo di prova in LAN. La modalità locale e quella WebRTC condividono la Emeet 1 e si provano una alla volta, a Rover fermo.

La pagina **Prova video WebRTC** è servita dall’HP e si apre dall’**Hub dispositivi**, accanto a **Mappa Live** e **Prova video WS**. Riceve il flusso di MediaMTX via WebRTC/WHEP e usa il WebSocket video esistente per configurare USB 1. Il radiocomando usa lo stesso collegamento di controllo della prova WS. GStreamer legge il MJPEG di `ustreamer` da `127.0.0.1:8081/stream`, così un solo processo apre la Emeet. Nella prova RTP i JPEG vengono incapsulati direttamente. Per il browser GStreamer decodifica MJPEG, codifica H.264 e pubblica su MediaMTX via RTSP locale. MediaMTX avvia il publisher quando il player richiede `usb1` e lo chiude dopo che l’ultimo lettore si disconnette. [Pubblicazione con GStreamer](https://mediamtx.org/docs/publish/gstreamer) · [Lettura WebRTC e WHEP](https://mediamtx.org/docs/read/webrtc)

La C960 standard arriva a 1080p a 30 fps. Il Pi 4 dichiara codifica H.264 fino a 1080p a 30 fps. Il selettore della prova richiede 15 o 30 fps a `ustreamer`. Usare `/state` per verificare la cattura effettiva. [Specifiche Emeet](https://emeet.com/en-uk/pages/compare-products) · [Specifiche Raspberry Pi 4](https://www.raspberrypi.com/products/raspberry-pi-4-model-b/specifications/)

## 1. Aggiornare Rover e HP

Sul Rover, dal terminale SSH di VS Code, a veicolo fermo e con Riproduzione e registrazione concluse:

```bash
cd /home/terminator/Documents &&
git pull --ff-only origin main &&
sudo systemctl restart terminator-rover.service
```

Sull’HP Ubuntu:

```bash
cd "$HOME/HP-linux" &&
git pull --ff-only origin main &&
bash hub/start-hub.sh
```

## 2. Installare GStreamer e MediaMTX sul Rover

Prima di installare, verificare se i mount di `/` e `/usr/local/bin` sono persistenti. Con `overlayroot` attivo i pacchetti e il binario installati nello strato temporaneo possono sparire al riavvio.

```bash
findmnt -T /usr/local/bin -o TARGET,SOURCE,FSTYPE
dpkg --print-architecture
sudo apt-get update &&
sudo apt-get install -y gstreamer1.0-tools gstreamer1.0-plugins-good \
  gstreamer1.0-plugins-bad gstreamer1.0-plugins-ugly gstreamer1.0-rtsp
```

Per Raspberry Pi OS **arm64**, installare la release MediaMTX usata per la verifica del file di configurazione. Il comando controlla il digest pubblicato prima di installare il binario. Per altri sistemi usare l’asset Linux della propria architettura. [Release MediaMTX v1.21.3](https://github.com/bluenviron/mediamtx/releases/tag/v1.21.3)

```bash
install_dir=$(mktemp -d) &&
archive=mediamtx_v1.21.3_linux_arm64.tar.gz &&
curl -fL "https://github.com/bluenviron/mediamtx/releases/download/v1.21.3/$archive" -o "$install_dir/$archive" &&
printf '%s  %s\n' '27f038237cb5f77a724f6afc58eca2798f2bc4edf9989895631a80eeb41a4fe2' "$install_dir/$archive" | sha256sum -c - &&
tar -xzf "$install_dir/$archive" -C "$install_dir" mediamtx &&
sudo install -m 755 "$install_dir/mediamtx" /usr/local/bin/mediamtx &&
mediamtx --version
```

## 3. Avviare il player WebRTC

Sul Rover aprire il player HTTPS sulla porta aggiuntiva `8443` con Tailscale Serve e avviare MediaMTX in primo piano. Il listener HTTP di MediaMTX resta su loopback. Il media WebRTC usa UDP `8189` sull’indirizzo Tailscale del Rover. Per il dispositivo che apre il browser servono le autorizzazioni della tailnet su **TCP 8443** e **UDP 8189**. Il browser accede al media tramite la tailnet, senza inoltro di porte Internet. [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) · [Connettività WebRTC MediaMTX](https://mediamtx.org/docs/features/webrtc-specific-features)

```bash
cd /home/terminator/Documents &&
mediamtx --validate-conf deploy/video-webrtc/mediamtx.yml &&
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8889 &&
bash deploy/video-webrtc/start.sh
```

Dal browser aprire **Hub dispositivi → Prova video WebRTC**. La pagina parte automaticamente a **640×480 e 30 fps**, applica **Sole forte** alla Emeet 1 e apre il player quando il Rover conferma la modalità. Modificando risoluzione o frequenza, il video riparte con i nuovi valori. La pagina riprova automaticamente se la configurazione fallisce, il collegamento cade o i fotogrammi si bloccano. **Chiudi e ripristina acquisizione** sospende i tentativi e riporta risoluzione e frequenza ai valori precedenti, se nessun altro li ha cambiati. **Riprendi video** riattiva la prova. Se hai aperto il player anche in un’altra scheda, chiudila per terminare il publisher. Il preset di esposizione usato per la prova rimane applicato.

Il radiocomando si abilita con video aggiornato e Rover raggiungibile. Come in Autopilota, **W/S** cambiano il gradino di entrambi i motori e **Q/E** applicano gradini opposti alle due ruote. Da fermo ogni ruota parte da ±20%, poi cambia di 10 punti percentuali a pressione fino a ±100%. Il gradino resta attivo al rilascio. **A/D** applicano una correzione progressiva fino a ±5 punti alle due ruote in direzioni opposte, che si azzera al rilascio. **STOP**, **Spazio** e **Esc** fermano il Rover. La perdita del focus, del video aggiornato o del collegamento ferma la trazione. Dopo la riconnessione serve una nuova pressione. In retromarcia verificare direttamente lo spazio dietro il Rover.

La pagina mostra per ciascuna ruota il gradino nominale e il comando PWM in uscita dopo rampa, correzione e trim. Lo storico JSON registra le variazioni di questi valori.

Lo **Storico diagnostico** esporta il JSON con RTT WebRTC, ping del radiocomando, FPS visualizzati, traffico H.264, jitter, pacchetti persi e impostazioni. Il percorso sottostante Tailscale si annota nel selettore. La stima da cattura a disegno compare solo se il browser fornisce il timestamp remoto. Il tempo da ricezione a disegno misura il tratto nel browser. Per una misura da camera a schermo usare il cronometro nell’inquadratura. [Metadati dei fotogrammi WebRTC](https://developer.mozilla.org/en-US/docs/Web/API/HTMLVideoElement/requestVideoFrameCallback)

Se l’encoder selezionato automaticamente è `v4l2h264enc` ma GStreamer restituisce un errore, fermare MediaMTX con `Ctrl+C` e ripetere con `VIDEO_WEBRTC_ENCODER=x264enc bash deploy/video-webrtc/start.sh`. Il fallback usa x264 con `zerolatency` e senza B-frame. Il bitrate di prova è 1.000 kbit/s ed è configurabile con `VIDEO_WEBRTC_KBPS`. Verificare insieme qualità, CPU e latenza prima di passare a 1080p.

## 4. Misurare il riferimento RTP/MJPEG sulla LAN

Usare una sola destinazione video alla volta. Configurare la camera con la pagina WebRTC, poi chiudere la scheda senza ripristinare per mantenere la modalità richiesta durante il test RTP. MediaMTX chiude il publisher quando si disconnette l’ultimo lettore. Verificare sul Rover la risoluzione e la frequenza effettive:

```bash
curl -fsS http://127.0.0.1:8081/state | python3 -m json.tool
```

Sul PC ricevente, nella stessa LAN del Rover, con GStreamer installato:

```text
gst-launch-1.0 -v udpsrc port=5000 ! "application/x-rtp,media=video,encoding-name=JPEG,clock-rate=90000,payload=26" ! rtpjpegdepay ! jpegdec ! autovideosink sync=false
```

Sul Rover, sostituire `192.168.1.50` con l’IP LAN del PC ricevente:

```bash
bash deploy/video-webrtc/usb1-gstreamer.sh rtp-mjpeg 192.168.1.50 5000
```

Se il video arriva a scatti per pacchetti fuori ordine, ripetere la prova aggiungendo `rtpjitterbuffer latency=30 drop-on-latency=true` prima di `rtpjpegdepay`. Registrare quel buffer come parametro della prova. [Buffer RTP GStreamer](https://gstreamer.freedesktop.org/documentation/rtpmanager/rtpjitterbuffer.html)

## 5. Confrontare e ripristinare

Riprendere con la stessa camera un cronometro visibile. Filmare nello stesso campo il cronometro reale e il monitor. Misurare mediana e 95º percentile della differenza, FPS effettivi e scatti. Confrontare sulla stessa LAN **Autopilota**, **WS Compresso**, **RTP/MJPEG** e **WebRTC**, poi ripetere WebRTC su hotspot. Il PING di Autopilota riguarda la telemetria. Per WebRTC, prima della prova aprire `chrome://webrtc-internals` o `edge://webrtc-internals` e registrare percorso ICE selezionato, RTT, FPS decodificati e pacchetti persi.

Per chiudere il servizio sperimentale, terminare MediaMTX con `Ctrl+C`. Per ripristinare la camera dopo la prova RTP, scegliere di nuovo la modalità 640×480 con acquisizione a 4 fps da **Prova video WS** oppure riavviare `terminator-rover.service` a Rover fermo. Per rimuovere l’indirizzo HTTPS sperimentale:

```bash
sudo tailscale serve --https=8443 off
```
