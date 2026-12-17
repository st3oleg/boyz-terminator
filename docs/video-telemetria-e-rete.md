# Video, PING della telemetria e rete del Rover

Stato del codice e osservazioni discusse il 23 novembre 2026. Le misure riportate dall'operatore sono indicazioni sul campo, non benchmark ripetuti sul Raspberry.

## Camere e indirizzi

`telemetry_server.py` avvia le due EMEET USB con `ustreamer`. La CSI è disattivata per impostazione predefinita. Quando la abiliti, il server la avvia con `rpicam-vid` (oppure `libcamera-vid`). Il codice non importa una nuova libreria Python per elaborare i fotogrammi: la CSI è letta come MJPEG dal processo `rpicam-vid`, mentre i preset EMEET sono applicati tramite `v4l2-ctl`. `tests/test_camera.py` è una prova separata che usa la porta `8081`: non avviarla insieme al server di telemetria.

| Camera | Video con RTT HTTP visibile | MJPEG senza interfaccia |
|---|---|---|
| EMEET USB 1 | `http://<IP_DEL_RASPBERRY>:8080/camera/usb1` | `http://<IP_DEL_RASPBERRY>:8081/stream` |
| EMEET USB 2 | `http://<IP_DEL_RASPBERRY>:8080/camera/usb2` | `http://<IP_DEL_RASPBERRY>:8082/stream` |
| CSI (se abilitata) | `http://<IP_DEL_RASPBERRY>:8080/camera/csi` | `http://<IP_DEL_RASPBERRY>:8080/camera/csi/stream` |

Il banner nel terminale mostra Mappa, Autopilota e le pagine **Video + Ping** delle camere abilitate. Gli URL MJPEG restano disponibili per i client che richiedono il video grezzo. Le pagine video hanno un selettore per le camere abilitate e un link ad Autopilota.

La CSI può impiegare circa un minuto a mostrare il primo frame: è quanto osservato sul rover. Non dedurre un guasto dal solo messaggio iniziale «Connessione video in corso». Se non parte, controlla il terminale del server e prova la camera separatamente dopo aver arrestato `telemetry_server.py`. La cattura CSI corrente è a 960×540, 10 fps; le due USB richiedono 640×480 a 30 fps all’avvio. Per ridurre il carico, imposta USB_START_FPS a 15 o 4 nel servizio Rover. Vedi [WebRTC su Autopilota](prova-video-webrtc.md#autopilota-hp). In Autopilota ogni miniatura richiede al massimo uno snapshot al secondo quando la scheda è visibile e il Rover è connesso. Se la foto precedente è ancora in arrivo, salta l'aggiornamento. Solo la camera selezionata usa il flusso continuo. I precedenti pulsanti FPS nella pagina cambiavano soltanto l'indicatore grafico e sono stati rimossi.

Le USB vengono rilevate prima tramite i link `/dev/v4l/by-id/*index0*`, poi tramite `/dev/v4l/by-path` e sysfs. Il numero `/dev/videoN` può cambiare quando si collegano periferiche: per verificare quale EMEET occupa `8081` o `8082`, leggere le righe `[INFO] Camera USB` all'avvio. L'ordine fisico stabile delle due webcam identiche non è stato verificato sul rover in tutte le combinazioni di collegamento.

## Riattivazione della CSI

Sul Raspberry del Rover apri il file di configurazione del servizio.

```bash
nano /home/terminator/.config/terminator/rover-01.env
```

Aggiungi o aggiorna la riga `CSI_CAMERA_ENABLED=1`, salva e riavvia il servizio.

```bash
sudo systemctl restart terminator-rover.service
```

Autopilota sul Rover e sull'HP mostra la CSI dopo la connessione al Rover. Per disattivarla di nuovo, imposta `CSI_CAMERA_ENABLED=0` e ripeti il riavvio.

## Cinque preset EMEET

Il **2 dicembre 2026** entrambe le EMEET mostravano `NO SIGNAL`. Le richieste Tailscale agli endpoint USB rispondevano, ma lo stato `/state` indicava `online: false` e `captured_fps: 0` per entrambe. La CSI forniva un fotogramma. Il problema risultava nella cattura USB sul Raspberry. La causa esatta e il ripristino delle EMEET restano da verificare. Per controllare a bordo, leggi `http://127.0.0.1:8081/state` e `http://127.0.0.1:8082/state`. [Riferimento della sessione](codice-0-inizio-dicembre.md)

Il cursore **Immagine** di Autopilota agisce sulle due USB, non sulla CSI. I tre livelli originali sono rimasti invariati; due estremi sono stati aggiunti:

| Livello | Esposizione richiesta (`exposure_time_absolute`) | Gain richiesto |
|---|---:|---:|
| Notturno+ | 600 (60 ms) | 30 |
| Notturno | 250 (25 ms) | 15 |
| Bilanciato | 80 (8 ms) | 0 |
| Diurno | 40 (4 ms) | 0 |
| Sole forte | 5 (0,5 ms) | 0 |

Il server imposta l'esposizione manuale, interroga i limiti V4L2 di **ciascuna** webcam, adatta i valori alla gamma supportata e prova a rileggerli dopo l'applicazione. Il messaggio sotto il cursore mostra i valori letti oppure segnala che la lettura non è disponibile. `Bilanciato` viene applicato all'avvio; il preset salvato nel browser viene reinviato quando Autopilota apre il WebSocket, e poi quando si sposta il cursore. Queste chiamate `v4l2-ctl` non elaborano continuamente i frame. I valori Notturno+ non rappresentano necessariamente il massimo hardware: dipendono dai limiti che il dispositivo dichiara, dal frame rate e dal rumore accettabile.

Una dominante rosa/rossa della **CSI** in piena luce è compatibile con un modulo NoIR, privo di filtro infrarosso; dalla sola immagine non si può confermare il modello. Per colori fedeli di giorno, un modulo NoIR può richiedere un filtro IR-cut. [Raspberry Pi descrive la dominante rosa nelle camere NoIR](https://www.raspberrypi.com/products/pi-noir-camera-v2/).

## Significato dei numeri di latenza

**Conservare questa distinzione nel codice e nell'interfaccia:**

- **PING in Autopilota = età della telemetria WebSocket**, calcolata come `Date.now() - data.timestamp` quando arriva un messaggio `telemetry`. L'operatore ha chiesto esplicitamente di non cambiarne il significato. Il valore comprende ritardo di produzione, accodamento, trasporto e gestione nel browser; dipende anche dalla sincronizzazione degli orologi di browser e rover.
- **RTT nelle pagine camera = Round Trip Time** di una piccola richiesta HTTP dal browser a `/camera/ping` e ritorno. HTTP (*Hypertext Transfer Protocol*) è il protocollo della richiesta, non un'altra misura del tempo. L'RTT non misura il ritardo del fotogramma.
- Il riscontro **INPUT → ROVER** è un'ulteriore misura dei comandi WebSocket e va letto separatamente.

Per questo 200 ms di RTT camera e 1200 ms di PING in Autopilota non sono direttamente confrontabili. Durante la chat sono stati riferiti valori di circa 500–700 ms di PING prima e fino a 1200 ms dopo; la causa non è stata confermata. La CSI e le miniature aggiungono carico di CPU/rete, mentre i nuovi preset aggiungono soprattutto chiamate V4L2 al cambio impostazione o alla connessione. Le riduzioni di traffico sopra descritte non sono ancora state misurate con un confronto controllato sul rover.

Per isolare il problema, annotare nello stesso intervallo: PING di Autopilota, RTT di una pagina camera, camera selezionata, preset, stato della rete e latenza INPUT → ROVER. Confrontare pagina Autopilota aperta/chiusa e, se possibile, hotspot del telefono con un'altra rete. Se cresce solo il PING, controllare anche accodamento WebSocket, carico del server/browser e sincronizzazione oraria; se crescono entrambi, indagare rete e saturazione. Un riavvio completo del rover era previsto, ma il suo esito non è documentato qui.

L'hotspot del telefono può essere influenzato da copertura cellulare, carico, risparmio energetico o temperature anomale. Il ritorno a temperatura normale non è di per sé una causa probabile di peggioramento; caldo e freddo estremi possono invece limitare il telefono. [Indicazioni Google sulla temperatura durante l'hotspot](https://support.google.com/pixelphone/answer/15679416), [indicazioni Apple sulla temperatura](https://support.apple.com/en-us/118431).

## Prove video del 15 dicembre 2026

La pagina **Prova video WS** sull’HP riceve JPEG della Emeet 1 da un collegamento separato dal radiocomando. Richiede un fotogramma alla volta e mostra gli FPS effettivamente disegnati. Le prime interruzioni erano dovute a JPEG USB 1 rifiutati per i byte aggiuntivi dopo il marcatore di fine immagine. Il server ora taglia quei byte. USB 1 e USB 2 hanno risposto con HTTP 200 dagli snapshot sulle porte `8081` e `8082`. Il preset **Sole forte** sulla sola USB 1 è stato confermato con lettura `exp 5`, pari a 0,5 ms, e `gain 0`. Entrambi i collegamenti della pagina si riconnettono automaticamente e la guida è disponibile quando video e controllo sono aggiornati. Dopo una caduta serve una nuova pressione per riprendere la marcia.

Il primo registro, `diagnostica-video-ws-2026-12-15T10-31-48.476Z.json`, contiene 170 fotogrammi a 640×480. La lettura dello snapshot sul Rover aveva mediana circa 2 ms e il disegno nel browser circa 1 ms. Con Sole forte, a seconda della cadenza richiesta, la sola attesa tra metadati e JPEG completo aveva mediana tra circa 436 e 534 ms. Nella stessa sessione Diurno e Bilanciato produssero JPEG molto più piccoli, ma il registro non mostra se quelle immagini fossero leggibili per la guida. Il percorso era annotato come diretto.

Nel registro `diagnostica-video-ws-2026-12-15T11-06-57.724Z.json`, l’unico confronto Originale/Compresso a pari frequenza era a 15 fps. Con Sole forte e 640×480, il tempo mediano richiesta → disegno scese da 619 a 349 ms, con JPEG da 75,2 a 24,9 KB. Il profilo Compresso a 4 fps, presente da solo in quel registro, ottenne 2,7 fps visualizzati, 354 ms mediani e 48 ms mediani di compressione sul Raspberry.

Il confronto alternato successivo, `diagnostica-video-ws-2026-12-15T12-49-01.327Z.json`, contiene 430 fotogrammi a 640×480 con Sole forte. Il percorso Tailscale non è annotato. I ritardi sotto si riferiscono ai fotogrammi arrivati, dal momento della richiesta al disegno. Due richieste Originale a 4 fps sono andate in timeout e non sono incluse nei percentili.

| FPS richiesti | Profilo | JPEG mediano | Ritardo mediano / 95° percentile | FPS visualizzati mediani | Compressione mediana / 95° percentile |
|---:|---|---:|---:|---:|---:|
| 4 | Originale | 73,5 KB | 596 / 1.637 ms | 1,35 | — |
| 4 | Compresso | 24,8 KB | 396 / 817 ms | 2,4 | 50 / 99 ms |
| 15 | Originale | 72,9 KB | 456 / 694 ms | 2,2 | — |
| 15 | Compresso | 24,8 KB | 361 / 672 ms | 2,7 | 49 / 88 ms |

La cattura di Autopilota `20261215-1250-27.9565178.mp4` dura 28,8 s ed è registrata a 30 fps. Contando i cambi visibili dell’immagine della Emeet 1 si stimano circa 4 aggiornamenti al secondo. Senza un riferimento temporale inquadrato, il filmato permette di valutare la cadenza ma non di misurare il ritardo da camera a schermo. Il PING di Autopilota continua a rappresentare l’età apparente della telemetria.

La prova successiva usa GStreamer con RTP/MJPEG come riferimento locale e MediaMTX con H.264/WebRTC per il browser. Rimane da verificare la latenza effettiva in LAN e da remoto, a parità di scena. [Guida alla prova video WebRTC](prova-video-webrtc.md)

Dopo una perdita di connessione, USB 1 ha continuato a fornire snapshot a 640×480 e il WebSocket di controllo ha risposto. MediaMTX accettava la connessione locale sulla porta `8889` senza fornire una risposta HTTP. Il tentativo di riavvio ha trovato la porta RTSP `8554` occupata. La guida descrive come identificare il processo, riavviare una sola istanza e verificare il ritorno dei fotogrammi. [Recupero del video WebRTC](prova-video-webrtc.md#recuperare-il-video-dopo-una-perdita-di-connessione)

### Video dal vivo e registrazioni al 16 dicembre 2026

Il codice locale distingue tre percorsi. Verificare sul Rover le versioni installate e gli FPS effettivi.

| Pagina | Video richiesto |
|---|---|
| Autopilota HP con mappa condivisa | WebRTC/WHEP per la USB principale su HTTPS porta 8443 nei browser compatibili. Il parametro `video=mjpeg` forza MJPEG. La CSI usa MJPEG. |
| `/automatico.html` sul Rover | MJPEG di recupero. |

Il lettore HP richiede `/usb1/whep` o `/usb2/whep` come previsto dalla [configurazione MediaMTX](../deploy/video-webrtc/mediamtx.yml). Le due USB richiedono 30 fps. Vedi [WebRTC su Autopilota](prova-video-webrtc.md#autopilota-hp).

Per il browser GStreamer converte MJPEG in H.264 e lo pubblica su MediaMTX. In parallelo [Video + LiDAR](../modules/filare_recording.py) legge il flusso MJPEG locale della camera scelta e lo copia con FFmpeg in `video.mkv`. Cambiare lettore lascia invariato il peso dei file. Conservare MKV, JSON missione e `lidar.jsonl`. Il tempo video sul Raspberry è `capture.video.time_origin` più il PTS espresso in secondi. Una copia H.264 può perdere dettagli o modificare l’origine temporale. Verificare i PTS prima di usarla per la fusione.

## Versioni Git discusse

Il ramo aggiornato è `main`. Nel repository consultato durante la chat, `4109cad` (23 novembre 2026, 10:02 CET) è l'ultimo commit prima dei cinque preset: contiene soltanto Notturno, Bilanciato e Diurno. È una versione di prova storica, precedente anche alle pagine Video + Ping. L'operatore ha poi scelto di tornare al codice aggiornato, non di attribuire il problema di latenza alla versione.

Su una copia Git che contiene quei commit, `git switch main` torna al ramo corrente. Se serve aggiornare il ramo dal remoto: `git fetch origin` seguito da `git pull --ff-only origin main`, dopo aver controllato `git status --short`. Un ramo creato in PowerShell con `git switch -c prima-dei-cinque-preset 4109cad` resta locale finché non viene pubblicato; un `git pull` sul rover non trasferisce automaticamente quel ramo. Non sovrascrivere modifiche locali non salvate quando si cambia ramo.

## Registrazione in Riproduzione

Dalla pagina HP puoi attivare **Registra traccia + LiDAR + USB 1** a Rover collegato. Con guida ferma il pulsante prepara la registrazione per la partenza. In marcia avvia un nuovo file dalla posizione corrente. Verifica che la USB 1 sia la camera desiderata, che il COIN-D6 sia libero e che i tre contatori aumentino. **Termina registrazione** lascia invariata la guida. STOP e la fine della corsa portano prima i motori in neutro, poi richiedono la chiusura della registrazione. Alla ripresa verifica lo stato del pulsante.

Il Raspberry salva in `missions/` un JSON con nome della missione di origine, FIX validi distinti, tempi e prua, e in `missions/media/<id>/` gli allegati disponibili. Il JSON descrive la traiettoria dell'antenna GNSS. Le orme visibili nel filmato e la posizione delle ruote richiedono una verifica geometrica separata. Il registratore usa la stessa base temporale e gli stessi formati di Autopilota. La disponibilità degli allegati si verifica dopo il salvataggio. Sotto 256 MiB liberi oppure dopo 10.000 FIX la registrazione si interrompe. I controlli di spazio sono periodici.

Sincronizza da **Registrazioni** sull'HP e scarica anche MKV e JSONL prima di riavviare un Raspberry con overlay temporaneo. [Analisi su Windows](../Visione/README_Visione.md). La funzione è passiva, senza interventi di arresto per gli ostacoli. Esegui le verifiche di acquisizione in condizioni controllate e senza persone nella traiettoria.
