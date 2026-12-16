# Comandi operativi del Rover

Guida rapida per avviare il Rover e lanciare i programmi di prova presenti in `tests/`. I comandi assumono che il progetto sia installato sul Raspberry in `/home/terminator/Documents`, come configurato in `telemetry_server.py`.

## Avvio del Rover

### Arrestare i processi precedenti

```bash
sudo killall -q -9 python3 ustreamer 2>/dev/null || true
```

Questo comando termina **tutti** i processi chiamati `python3` e `ustreamer`, inclusi i test LiDAR, camera e motori eventualmente attivi. Usalo solo quando vuoi fermare tutte queste attività; se devi chiuderne una sola, usa `Ctrl+C` nel terminale in cui l'hai avviata.

### Avviare il server Rover

```bash
python3 /home/terminator/Documents/telemetry_server.py
```

Lascia aperto il terminale mentre usi il Rover. Per arrestare il server, premi `Ctrl+C` in quel terminale.

- Mappa: `http://terminator.local:8080` oppure `http://<IP_DEL_RASPBERRY>:8080`
- Plancia: `http://terminator.local:8080/plancia.html` apre l'interfaccia sull'HP.
- Recupero: `http://terminator.local:8080/automatico.html` apre la pagina locale con il video MJPEG.
- Riproduzione traccia (validazione e anteprima, senza comando motori): `http://terminator.local:8080/riproduzione.html`

Sostituisci `<IP_DEL_RASPBERRY>` con l'indirizzo LAN o Tailscale effettivo. Il pulsante **Plancia** in Mappa Live apre `plancia.html`.

## Avvio su richiesta dall'Hub

Per usare la bussola, installa e abilita anche il [servizio di acquisizione WT9011DCL](docs/witmotion-wt9011dcl-raspberry.md#5-avviare-il-client-github-con-il-rover).

Il pulsante **Apri la pagina del Rover** in **Hub dispositivi** attende HTTP 200 da `/healthz` e apre Autopilota sull'HP. Il WebSocket e i video raggiungono direttamente il Rover tramite Tailscale Serve. Vedi la [guida Hub dispositivi](https://github.com/st3oleg/HP-linux/blob/main/docs/hub-dispositivi.md). La prima connessione alla porta `8080` sull'indirizzo Tailscale del Rover avvia il servizio. L'HP e il browser devono poter raggiungere il Rover via Tailscale.

Dopo il pull, installa e abilita le unità sul Raspberry del Rover. Esegui l'operazione a Rover fermo, dopo aver chiuso eventuali istanze precedenti che occupano la porta.

```bash
cd /home/terminator/Documents &&
sudo install -m 644 deploy/systemd/terminator-rover.{socket,service} /etc/systemd/system/ &&
sudo systemctl daemon-reload &&
sudo systemctl enable --now terminator-rover.socket
```

Prima della prima richiesta è normale che `terminator-rover.socket` sia `active` e `terminator-rover.service` sia `inactive`. Un `git pull` aggiorna i file nel clone. Se systemd risponde `Unit ... not found`, esegui l'installazione indicata sopra. Per ripristinare l'avvio dopo una prova diagnostica, usa `sudo systemctl start terminator-rover.socket`.

Con `overlayroot` attivo, installa o aggiorna le unità nel filesystem persistente. Un'installazione fatta solo nello strato scrivibile dell'overlay può sparire al riavvio. Per verificare l'avvio automatico, chiudi le pagine del Rover, riavvialo da fermo ed esegui dalla radice del repository, prima di aprire la plancia:

```bash
bash deploy/systemd/test-rover-socket.sh
```

Il test verifica che il socket sia in ascolto e il servizio ancora inattivo. Poi invia una richiesta a `/healthz` per provare l'attivazione. Se la prova riesce, il servizio rimane attivo. Per verificare anche il percorso dall'Hub, ripeti il boot e usa **Apri la pagina del Rover** come prima richiesta.


Il 27 novembre 2026 l'operatore ha confermato l'avvio dall'Hub e il FIX con il Rover fermo. I dettagli sono nella [diagnostica RTK](docs/gap_analisi_risoluzione_GPSRTK.md#verifica-del-27-novembre-2026).

## Aggiornamento della pagina nel browser

In Chrome su Windows, usa `Ctrl+Shift+F5`, `Ctrl+Shift+R` oppure `Ctrl+F5` per ricaricare la pagina ignorando la cache. Puoi farlo dopo aver aggiornato i file HTML sul Raspberry.

## Posizione antenna Base RTK

Il Rover legge la posizione di riferimento della Base da `GET /api/state` ogni 5 secondi e la invia alla mappa. Usa la stessa origine HTTP dell'uplink verso la Base. La Base determina le coordinate da RTCM 1005/1006 o da NMEA GGA quando disponibile.

```bash
BASE_TAILSCALE_HOST=100.85.248.82 python3 -u /home/terminator/Documents/telemetry_server.py
```

Se la Base non risponde o non ha coordinate valide, la mappa nasconde il marker. Le installazioni con `BASE_LAT` e `BASE_LON` già impostate usano quei valori come riserva. La posizione di riferimento non alimenta i campioni GNSS in Scatter Analysis.

Lo stato mostrato in mappa riflette la qualità NMEA ricevuta dal rover. `SINGLE` significa soluzione autonoma senza RTK; `FIX` richiede una soluzione RTK fixed dal ricevitore e correzioni funzionanti.

## Scatter Analysis

Apri `/scatter_analysis.html` sul Rover. Con il veicolo fermo, premi **Avvia** e osserva lo stato RTK durante la raccolta. Il selettore accanto al raggio offre **mm**, **cm** e **m**, con **cm** all'apertura. Cambiando unità, si aggiornano assi, grafici e metriche CEP e 2DRMS. Il raggio fisico e i campioni raccolti si conservano.

CEP e 2DRMS descrivono la dispersione dei punti rispetto al centro della serie. Per una prova in FIX, avvia la raccolta quando il ricevitore mostra FIX e verifica che lo stato rimanga stabile. Il grafico Base richiede fix con timestamp e resta vuoto se il Rover riceve solo la posizione di riferimento.

## Guida manuale in Autopilota

| Comando | Effetto |
|---|---|
| **W/S** o **↑/↓** | Cambia il gradino di entrambi i motori. |
| **Q/E** o **←/→** | Cambia il gradino in direzioni opposte tra sinistra e destra per curvare. Il gradino resta impostato al rilascio. |
| **A/D** tenuti premuti | Aggiunge una curva dolce al comando corrente. Con **D** la correzione sale in 0,5 s fino a +5 punti PWM a sinistra e −5 a destra. **A** fa l'opposto. Il rilascio azzera la correzione in 0,1 s. |
| **1/2** | Aumenta il gradino del singolo motore sinistro o destro. |
| **Spazio** o **STOP** | Interrompe le rampe e arresta la trazione al ricevimento del comando. |

Per i gradini, il Rover aspetta 0,15 s dall'ultimo cambio di richiesta e raggiunge il bersaglio in 0,5 s. La correzione dolce parte subito e non avvia né inverte un singolo lato. In **Riproduzione**, la guida manuale conserva WASD a gradini e usa gli stessi tempi di attesa e rampa.

## Trim e curva di calibrazione motori

Il cursore **Trim differenziale** corregge una deriva costante. Un valore positivo aumenta il comando del motore destro e riduce quello sinistro. A `40%` nominale e trim `+5%`, il driver riceve circa `38%` a sinistra e `42%` a destra. Il trim è salvato in `motor_calibration.json` e limitato a ±20%. Le barre PWM mostrano il comando di uscita con trim, rampe e correzione A/D applicati. La traccia registra anche i comandi nominali.

Durante una prova di calibrazione rettilinea, lascia trim a `0%`, disattiva dry-run, percorri tratti dritti a ogni potenza nominale e attendi almeno 2 secondi dopo ogni cambio prima di raccogliere la velocità. Registra la prova con GNSS FIX. Il logger salva un punto a ogni nuovo aggiornamento GNSS (circa 1 Hz), insieme a velocità, comando motori, stato RTK, satelliti, orientamento IMU, età dei dati e stato/età RTCM. Queste metriche sono solo diagnostiche e non modificano i comandi né il Pure Pursuit.

Per estrarre il riepilogo CSV della curva misurata:

```bash
python3 /home/terminator/Documents/tools/analyze_motor_calibration.py /home/terminator/Documents/missions/<traccia_calibrazione>.json
```

Il programma calcola la velocità dallo spostamento tra posizioni GNSS consecutive e usa solo intervalli FIX con dry-run spento, trim zero, comandi uguali sui due lati e comando stabile da almeno 2 secondi. Produce velocità mediana/minima/massima per livello di potenza. Il CSV è diagnostico e non viene caricato automaticamente dal controllo. `Fix_1.json` precede il salvataggio delle potenze; le nuove prove a 30% e 50% sono state usate per costruire manualmente il profilo sperimentale `profilo_guida.json`. La guida completa è in [docs/calibrazione-motori-e-tracce.md](docs/calibrazione-motori-e-tracce.md).

## Registrazione filare con video e LiDAR

1. Apri `plancia.html` e seleziona la camera da registrare. Inserisci il nome del filare e premi **Video + LiDAR** nella barra REC. La camera registrata è quella selezionata all'avvio.
2. Premi **Salva**. Il Raspberry salva la traccia nella cartella delle missioni e gli allegati in `media/<id-sessione>/` al suo interno. La plancia segnala sensori mancanti, acquisizioni interrotte e file disponibili. Puoi usare di nuovo lo stesso nome per un secondo passaggio. Ogni sessione conserva il proprio JSON con lo stato RTK per punto.
3. Sull'HP apri **Registrazioni**, scegli il Rover e premi **Sincronizza nuove missioni**. Seleziona la missione e scarica gli allegati quando il Rover è raggiungibile. Il video è un file MKV con fotogrammi MJPEG riproducibile, per esempio, con VLC.

Il Raspberry deve avere `ffmpeg` nel PATH del servizio Rover. FFmpeg salva il flusso locale MJPEG senza ricodificarlo. Il LiDAR COIN-D6 usa `/dev/ttyUSB0` a 230400 baud. Imposta `ROVER_LIDAR_PORT` nell'ambiente del servizio per scegliere un'altra porta, preferibilmente un link stabile in `/dev/serial/by-id/`. Chiudi la mappa diagnostica LiDAR prima della sessione per liberare la porta seriale.

Il JSON della missione contiene `capture.started_at` e `capture.ended_at` in secondi Unix del Raspberry. Per allineare il video usa i PTS del file MKV a partire da `capture.video.time_origin`. L'ultimo fotogramma può arrivare durante la chiusura del flusso. Il file LiDAR ha un oggetto JSON per pacchetto con `timestamp` assegnato alla ricezione e campioni `[angolo rispetto al Rover in gradi, distanza in mm, confidenza]`. I timestamp di video e LiDAR indicano la ricezione sul Raspberry.

## Riproduzione supervisionata

La prima prova ad anello è stata riportata il **2 dicembre 2026, nel pomeriggio**. Gli hash HP e Rover, gli orari dei push e il confine tra il giro osservato e le modifiche successive sono nel riferimento [Codice 0 di inizio dicembre](docs/codice-0-inizio-dicembre.md).

La pagina **Riproduzione** dell'HP permette di scegliere o modificare una missione, validare posa e bussola a Rover fermo, agganciare la traccia dalla posa attuale e avviare o riprendere la guida. Il Raspberry applica Pure Pursuit, il profilo motori e i controlli di arresto. La [guida di riproduzione](docs/riproduzione-traccia.md) descrive i passaggi, le soglie e la diagnosi.

Il controllore da terminale `modules.follow_route` usa lo stesso profilo `profilo_guida.json` e ha una procedura e soglie proprie. L'esempio seleziona il tratto in avanti di `MappaComandoGiusta_1795443596.json` fino al punto 46. [Controllore locale sul Raspberry](docs/riproduzione-traccia.md#controllore-locale-sul-raspberry)

## Programmi di test

Gli script si trovano in `/home/terminator/Documents/tests/`. Esegui ogni prova in un terminale separato e termina con `Ctrl+C` o con il comando indicato.

### Mappa 2D del LiDAR

```bash
python3 /home/terminator/Documents/tests/test_lidar.py
```

Il programma legge il COIN-D6 da `/dev/ttyUSB0` a 230400 baud e avvia la pagina sulla porta `8085`:

- `http://terminator.local:8085`
- `http://<IP_DEL_RASPBERRY>:8085`

Premi `Ctrl+C` nel terminale per chiudere il server LiDAR. Se il sensore non viene rilevato, controlla il collegamento seriale e il nome della porta.

### Prova manuale dei motori

```bash
python3 /home/terminator/Documents/tests/test_motori.py
```

È un test diretto del driver Cytron: i tasti `W/S` comandano avanti/indietro, `A/D` la rotazione, `1/2` un motore alla volta, `T` avvia una sequenza automatica fino al 60%, `Spazio` porta i comandi a zero e `Q` esce. All'uscita lo script prova a riportare i motori al neutro.

**Prima della prova**, solleva le ruote, tieni libera l'area e scollega l'apparato di taglio. Il test e il servizio Rover usano GPIO22 (pin fisico 15) per il motore sinistro e GPIO19 (pin fisico 35) per il motore destro. Verifica che il cablaggio corrisponda prima di alimentare il driver. [Mapping del test](tests/test_motori.py) · [Mapping del servizio](modules/motor.py)

#### Schema del connettore a 40 pin

Nella prova precedente, il motore sinistro su GPIO18 (pin fisico 12) si arrestava a intervalli regolari. Dopo lo spostamento del filo su GPIO22 (pin fisico 15), l'operatore ha osservato molti meno scatti nel test da terminale. [Scheda trazione](docs/calibrazione/trazione-sicurezza.md#cablaggio-dei-motori)

I numeri al centro sono i pin fisici. `—` indica un GPIO senza uso documentato. `?` indica un bus o un collegamento da verificare prima di riusare i pin.

```text
Funzione lato dispari      Pin   Pin   Funzione lato pari
──────────────────────────────────────────────────────────────
3,3 V                       1     2    5 V
GPIO2  I²C ?                3     4    5 V
GPIO3  I²C ?                5     6    GND
GPIO4  —                    7     8    GPIO14  GNSS TX (dal Pi)
GND                         9    10    GPIO15  GNSS RX (al Pi)
GPIO17 —                   11    12    GPIO18  ex sinistro · scatti
GPIO27 —                   13    14    GND
GPIO22 SINISTRO            15    16    GPIO23  ex sinistro nel servizio
3,3 V                      17    18    GPIO24  —
GPIO10 SPI/UART4 ?         19    20    GND
GPIO9  SPI/UART4 ?         21    22    GPIO25  —
GPIO11 SPI/UART4 ?         23    24    GPIO8   SPI/UART4 ?
GND                        25    26    GPIO7   SPI ?
GPIO0  ID HAT              27    28    GPIO1   ID HAT
GPIO5  —                   29    30    GND
GPIO6  —                   31    32    GPIO12  —
GPIO13 —                   33    34    GND
GPIO19 DESTRO              35    36    GPIO16  —
GPIO26 —                   37    38    GPIO20  —
GND                        39    40    GPIO21  —
```

[Pinout ufficiale Raspberry Pi](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) · [Configurazione UART4](https://raw.githubusercontent.com/raspberrypi/firmware/master/boot/overlays/README#L5425)

### Prova delle videocamere

```bash
python3 /home/terminator/Documents/tests/test_camera.py
```

La regia di prova è sulla porta `8081` e avvia le camere USB e CSI quando le rileva:

- `http://terminator.local:8081`
- `http://<IP_DEL_RASPBERRY>:8081`

La prova camera usa la stessa porta `8081` del primo stream avviato da `telemetry_server.py`; non eseguire i due programmi contemporaneamente. Termina la prova con `Ctrl+C`.

La camera CSI è disattivata per impostazione predefinita. Imposta `CSI_CAMERA_ENABLED=1` nella configurazione del Rover e riavvia il servizio per farla comparire nella regia di Autopilota sul Rover e sull'HP. [Riattivazione della CSI](docs/video-telemetria-e-rete.md#riattivazione-della-csi)

Per vedere una sola camera con il ping del robot apri `http://<IP_DEL_RASPBERRY>:8080/camera/usb1` o `/camera/usb2`. Con la CSI attiva puoi aprire anche `/camera/csi`. Il valore mostrato è il tempo di andata e ritorno di una piccola richiesta HTTP tra browser e server, non il ritardo dei fotogrammi. Gli indirizzi `/stream` sulle porte `8081` e `8082` restano flussi MJPEG per applicazioni video e non possono mostrare un indicatore HTML.

Il controllo **Immagine** delle due EMEET offre cinque livelli: Notturno+, Notturno, Bilanciato, Diurno e Sole forte. I due livelli estremi richiedono più esposizione/gain o meno esposizione rispetto ai tre preset precedenti. Il server legge i limiti V4L2 di ciascuna webcam e adatta i valori richiesti; il messaggio sotto al cursore mostra quelli realmente applicati. Un'immagine CSI fortemente rosa alla luce diurna può indicare una camera NoIR senza filtro infrarosso: in quel caso serve un filtro IR-cut per colori fedeli.

In Autopilota l'indicatore **PING** mostra sempre l'età della telemetria WebSocket (`ora del browser - timestamp inviato dal robot`); non è l'RTT HTTP delle pagine camera. Le miniature richiedono al massimo una foto al secondo per camera. Lo stream CSI è limitato a 960×540 e 10 fps per ridurre il traffico. I vecchi pulsanti FPS non modificavano lo stream e sono stati rimossi.

Per le verifiche di latenza, l'avvio lento della CSI, i limiti dei preset e i comandi Git discussi, consulta [docs/video-telemetria-e-rete.md](docs/video-telemetria-e-rete.md).

## Riferimento ai file

| Script | Funzione | Porta/interfaccia |
|---|---|---|
| `telemetry_server.py` | Telemetria, mappa, teleoperazione e stream video del Rover | HTTP `8080` (anche CSI), USB `8081` e `8082`, WebSocket `/ws` |
| `tests/test_lidar.py` | Acquisizione LiDAR e visualizzazione mappa 2D | Seriale `/dev/ttyUSB0` a `230400`; pagina `8085` |
| `tests/test_motori.py` | Comando diretto dei motori Cytron | GPIO; tastiera del terminale |
| `tests/test_camera.py` | Prova/regia delle videocamere | Pagina `8081`; stream USB interni `8082` e `8083` |

I test hardware non sono avviati automaticamente dal server Rover. Avviali solo quando serve provare il componente corrispondente.

## Integrazione RTK Base / Rover

Sul Raspberry Rover sono stati verificati la ricezione RTCM, il FIX da fermo, il marker ottenuto da `/api/state` e l'avvio su richiesta dall'Hub. L'architettura e le attività ancora da verificare sono descritte nella [guida RTK Base / Rover](docs/architettura-rtk-base-rover.md).

L'[hub su PC Ubuntu](docs/hub-ubuntu.md) conserva i dati dei dispositivi in PostgreSQL e serve la dashboard **Hub dispositivi**. Il codice in uso sull'HP è nel repository [HP-linux](https://github.com/st3oleg/HP-linux). La [procedura iniziale di fase 2](docs/fase-2-hub-ubuntu.md) documenta il prototipo con dispositivi simulati. La [fase 1](docs/fase-1-hub-ubuntu.md) raccoglie misure e definisce il formato dei dati. I comandi di teleoperazione e RTCM usano i collegamenti diretti.

La pagina statica in `static/` è pubblicabile su Netlify tramite `netlify.toml`. Impostare `apiBaseUrl` in `static/runtime-config.js` a un endpoint HTTPS della Base raggiungibile dal browser Tailscale. Netlify da solo non rende pubbliche le API private Tailscale; per accesso senza VPN servirà un endpoint relay autenticato.

Il Rover usa le variabili `BASE_TAILSCALE_HOST`, `BASE_RTCM_PORT` (predefinita `5000`), `BASE_API_URL` e `BASE_API_TOKEN` per collegamento RTCM e uplink. Non inserire il token nel frontend o nel repository.


## Navigazione per l’IA

Per l’avvio e le API parti da [telemetry_server.py](telemetry_server.py). Per una modifica mirata apri l’indice di **modules**, **static** o **deploy**. Per soglie e stato delle prove apri l’indice di **docs** e consulta [AGENTS.md](AGENTS.md) prima di intervenire sul Rover.

[Indice della cartella superiore](../README_Terminator.md).

## Inventario della cartella

### Sottocartelle

- [deploy/](deploy/README_deploy.md)
- [docs/](docs/README_boyz-terminator-main-docs.md)
- [Geofencing/](Geofencing/README_Geofencing.md)
- [hub/](hub/README_boyz-terminator-main-hub.md)
- [missions/](missions/README_boyz-terminator-main-missions.md)
- [modules/](modules/README_modules.md)
- [schemas/](schemas/README_boyz-terminator-main-schemas.md)
- [static/](static/README_static.md)
- [tests/](tests/README_tests.md)
- [tools/](tools/README_boyz-terminator-main-tools.md)

### File

- [.gitignore](.gitignore)
- [AGENTS.md](AGENTS.md)
- [netlify.toml](netlify.toml)
- [profilo_guida.json](profilo_guida.json)
- [telemetry_server.py](telemetry_server.py)

### Cartelle di servizio

- [.git/](.git/) contiene metadati o file generati localmente.
- [__pycache__/](__pycache__/) contiene metadati o file generati localmente.
