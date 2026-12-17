# Video, PING della telemetria e rete del Rover

Osservazioni sul campo del 23 novembre e del 9 dicembre 2026. Il [ritardo video da remoto](#problemi-non-risolti) resta aperto.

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

## Problemi non risolti

### Il video delle EMEET arriva fino a 3 secondi dopo il movimento

Il 9 dicembre, in Autopilota sull'HP, la bussola seguiva la rotazione del Rover prima che il movimento fosse visibile sulla EMEET USB 1. L'operatore ha riferito fino a circa 3 secondi di ritardo tra la pressione del tasto e il movimento visibile, mentre i comandi e la bussola rispondevano prima. In due prove con Lenovo e Raspberry sullo stesso hotspot non ha percepito il ritardo video. Il problema si è ripresentato in teleoperazione da remoto.

#### Scarto degli orologi corretto

- Prima della sincronizzazione la plancia mostrava `PING 3029 ms` e, per l'ultimo comando, RTT di 183 ms e andata stimata di 92 ms. Il PING confronta gli orologi del Lenovo e del Raspberry a ogni messaggio di telemetria. Il flusso MJPEG mostra i JPEG ricevuti senza programmare la visualizzazione in base all'orologio del Raspberry.
- Il test NTP verso l'HP dal Lenovo, `w32tm /stripchart /computer:stefano-hp-notebook.taildc6798.ts.net /dataonly /samples:10`, ha dato `0x80072746` in tutti i campioni. Sul Raspberry `chronyd -Q` ha restituito `command not found`. L'HP non è stato configurato come riferimento orario in questa prova.
- Da PowerShell sul Lenovo, SSH con `BatchMode=yes` ha restituito `Permission denied`. SSH interattivo con password ha permesso di leggere cinque timestamp del Rover. Prima della sincronizzazione, i campioni erano compresi tra −3036 e −2944 ms, con mediana di −2989 ms. Il confronto include il tempo di transito SSH.
- Dopo `sudo timedatectl set-ntp true`, il Raspberry riportava `System clock synchronized: yes` e `NTP service: active`. Sul Lenovo, in PowerShell come amministratore, `Start-Service W32Time` seguito da `w32tm /resync` ha restituito esito positivo per la risincronizzazione. Il successivo `w32tm /query /status` ha restituito `0x80070426` perché il servizio risultava fermo al momento della lettura.
- La misura SSH ripetuta ha dato valori tra −142 e −51 ms. Il PING della plancia è sceso a 54–108 ms negli screenshot e, secondo l'operatore, era coerente con la risposta della bussola. Il ritardo visibile del video è rimasto. Un altro screenshot riportava RTT di 773 ms e andata stimata di 386 ms per l'ultimo comando.

Per ripetere la misura dal **Lenovo**, in PowerShell con accesso SSH al Rover:

```powershell
ssh -o ConnectTimeout=5 terminator@100.73.187.83 'for i in 1 2 3 4 5; do date +%s%3N; sleep 1; done' |
    ForEach-Object {
        if ($_ -match '^\d+$') {
            $lenovo = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
            "Rover meno Lenovo: $([long]$_ - $lenovo) ms"
        }
    }
```

#### Percorso di rete verificato

- `tailscale status` sul Lenovo mostrava il Rover attivo tramite `relay "fra"`. `tailscale netcheck` riportava `UDP: true` su entrambi, `MappingVariesByDestIP: false` sul Raspberry e `true` sulla prima rete del Lenovo. Il Lenovo indicava UPnP e un dispositivo che rispondeva alla discovery da un indirizzo diverso dal gateway. Questi dati non individuano da soli il lato che impedisce la connessione diretta.
- Cambiando rete al Lenovo, tutti e dieci i tentativi di `tailscale ping 100.73.187.83` sono rimasti su `DERP(fra)`, tra 105 e 396 ms, con esito `direct connection not established`. Le reti, riferite come gemelle, funzionavano nelle prove singole. Non è stato registrato un confronto remoto con collegamento `direct`.
- L'HP ospita la pagina. Nella configurazione documentata, il browser raggiunge il Rover su Tailscale Serve per WebSocket e video. Il relay è un candidato per il ritardo da remoto. La saturazione della RAM era un'ipotesi iniziale e non sono state raccolte misure di memoria o swap che la confermino. [Percorso della plancia e del video](https://github.com/st3oleg/HP-linux/blob/main/docs/hub-dispositivi.md)

#### Preset, peso dei JPEG e prova a 4 fps

Cambiare camera da USB 1 a USB 2 e tornare a USB 1 per riaprire lo stream non ha prodotto un miglioramento apprezzabile. **Bilanciato** rendeva il video più reattivo di **Sole forte**, ma l'operatore riferiva che l'immagine in **Bilanciato** e **Diurno** non era leggibile nella scena della prova. **Sole forte** e **Bilanciato** hanno entrambi gain `0` e cambiano l'esposizione rispettivamente a 0,5 e 8 ms. La plancia riportava `exp 5, gain 0` per entrambe le USB in Sole forte.

Misure sulla USB 1 con risoluzione 640×480 e limite iniziale di 15 fps. Il peso è la media di cinque richieste locali a `/snapshot`. Gli FPS provengono da una lettura di `/state` per preset.

| Preset | JPEG medio | FPS catturati | FPS riportati per il client |
|---|---:|---:|---:|
| Sole forte | 76,0 kB | 14 | 7 |
| Diurno | 19,2 kB | 14 | 14 |
| Bilanciato | 11,8 kB | 13 | 14 |
| Notte | 6,9 kB | 14 | 14 |
| Notte+ | 7,0 kB | 9 | 8 |

Con Sole forte il JPEG medio pesava circa 6,4 volte quello di Bilanciato. In base ai campioni, quattro JPEG al secondo in Sole forte corrispondono a circa 2,4 Mbit/s di immagini, escluso l'overhead. Il commit [`b36e531`](https://github.com/st3oleg/boyz-terminator/commit/b36e531) ha portato a 4 fps il limite di entrambe le USB. Dopo l'aggiornamento sul Rover, per USB 1 lo stato riportava `desired_fps: 4`, `captured_fps: 4`, `queued_fps: 3` e 3 fps per il client. L'operatore osservava ancora un ritardo visibile fino a circa 3 secondi. Il limite a 4 fps da solo non ha risolto il problema.

Sul **Raspberry**, per ripetere la misura con la stessa inquadratura e un preset alla volta:

```bash
for i in 1 2 3 4 5; do
  curl -fsS --max-time 3 -o /dev/null -w '%{size_download} byte\n' http://127.0.0.1:8081/snapshot
  sleep 1
done
curl -fsS http://127.0.0.1:8081/state
```

#### Confronto con i test separati di motori e videocamere

L'operatore ha riferito una risposta visiva nettamente più rapida usando il test motori da terminale SSH e la pagina di prova video all'indirizzo `http://100.73.187.83:8081`. Lo screenshot mostra la USB 1 come camera principale e il pulsante **10 fps** selezionato. Il file che corrisponde alla schermata è [`tests/test_camera.py`](../tests/test_camera.py), indicato dall'operatore come `test_videocamera.py`. Il confronto è qualitativo. Manca una misura della latenza del fotogramma a parità di percorso di rete, risoluzione e preset.

| Aspetto | Test separati | Autopilota |
|---|---|---|
| Percorso video | Browser → server HTTP Python del test sulla porta `8081`. Le USB sono servite da `ustreamer` in locale sulle porte `8082` e `8083`. | Browser → Tailscale Serve HTTPS sul Rover → stream USB di `ustreamer`. L'HP serve la pagina. |
| Acquisizione USB | `ustreamer` richiede 1280×720 a 15 fps con due worker. Il test non applica i preset di esposizione di Autopilota. | `ustreamer` richiede 640×480 a 4 fps. Autopilota applica il preset selezionato tramite WebSocket e V4L2. |
| Invio dei JPEG | Un thread per camera legge lo stream locale e sovrascrive il JPEG precedente. Il server prende l'ultimo JPEG disponibile a ogni iterazione e salta i doppioni. | Il browser visualizza lo stream MJPEG di `ustreamer` senza il buffer Python del test. |
| Comandi di movimento | [`tests/test_motori.py`](../tests/test_motori.py) legge i tasti nel terminale SSH e scrive direttamente il PWM con `lgpio`. | I comandi arrivano via WebSocket. Per i gradini, il watchdog gestisce una rampa di 0,5 s che inizia dopo 150 ms di attesa. |

Il selettore **10 fps** cambia il ritmo con cui il server del test controlla se c'è un nuovo JPEG. Il valore a schermo non misura gli FPS ricevuti. Anche la banda di **circa 460 KB/s** è una stima basata su dimensioni fisse. Nello screenshot, i **628 ms** del test video sono il tempo di risposta HTTP di `/api/ping`. I **290 ms** del test motori sono il ping ICMP verso il client SSH. Entrambe le misure sono distinte dal tempo tra movimento e visualizzazione del fotogramma.

La rampa spiega una possibile differenza tra pressione del tasto e inizio del movimento. Il ritardo osservato dopo che la bussola ha iniziato a ruotare riguarda il percorso video. Nel test, tenere solo l'ultimo JPEG evita di conservare una coda di fotogrammi **prima** dell'invio. I dati già consegnati a TCP possono ancora accumularsi. Resta da capire quanto incidano la modalità di invio, il percorso HTTPS e i JPEG del preset Sole forte.

#### Verifiche ancora da fare

Con il servizio normale attivo, il test video chiuso, il Rover fermo e i motori disarmati, inquadrare un cronometro con la USB 1. Sul Lenovo confrontare **uno alla volta** lo [stream di produzione via HTTP diretto](http://100.73.187.83:8081/stream), lo [stesso stream via Tailscale Serve HTTPS](https://terminator.taildc6798.ts.net/video/usb1/stream) e Autopilota. Mantenere la stessa rete, inquadratura e preset **Sole forte**. Verificare che il preset resti applicato passando da una prova all'altra. Chiudere ogni stream prima di aprire il successivo per evitare di alterare il traffico.

- Se il ritardo compare solo via HTTPS, indagare il percorso Tailscale Serve. Se compare su entrambi gli stream di produzione, confrontarli con l'invio dell'ultimo JPEG usato dal test, a parità di esposizione, risoluzione e frequenza di acquisizione. Se gli stream di produzione sono rapidi e Autopilota resta indietro, verificare l'effetto della plancia e delle miniature.
- La [foto singola della USB 1](https://terminator.taildc6798.ts.net/video/usb1/snapshot) resta ferma dopo il caricamento. Valutarla appena compare dopo **Ctrl+Maiusc+R**. L'operatore ha riferito che, lasciata aperta, sembrava più vecchia del video. Manca un confronto misurato al momento del caricamento.
- Durante la prova annotare ritardo video, PING della telemetria, preset, FPS per il client e risultato di `tailscale ping 100.73.187.83` e `tailscale status`. Se si ottiene un collegamento diretto, ripetere con la stessa inquadratura per confrontarlo con DERP.
- In questa ricognizione era stato proposto uno stream WebSocket con una sola richiesta alla volta. L’esito delle prove successive è nella sezione del 15 dicembre.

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

In Riproduzione sotto i download scegli **Registra traccia + LiDAR + USB 1** oppure **Registra tutto**. La seconda modalità aggiunge sul Raspberry la traccia di riferimento e il registro guida. Entrambe salvano USB 1 in MKV con fotogrammi MJPEG indipendentemente dallo streaming WebRTC. Con guida ferma il pulsante prepara la registrazione per la partenza. In marcia avvia un nuovo file dalla posizione corrente. Verifica che la USB 1 sia la camera desiderata, che il COIN-D6 sia libero e che i tre contatori aumentino. **Termina registrazione** lascia invariata la guida. STOP e la fine della corsa portano prima i motori in neutro, poi richiedono la chiusura della registrazione. Alla ripresa verifica lo stato del pulsante.

Il Raspberry salva in `missions/` un JSON con nome della missione di origine, FIX validi distinti, tempi e prua, e in `missions/media/<id>/` gli allegati disponibili. Il JSON descrive la traiettoria dell'antenna GNSS. Le orme visibili nel filmato e la posizione delle ruote richiedono una verifica geometrica separata. Il registratore usa la stessa base temporale e gli stessi formati di Autopilota. La disponibilità degli allegati si verifica dopo il salvataggio. Sotto 256 MiB liberi oppure dopo 10.000 FIX la registrazione si interrompe. I controlli di spazio sono periodici.

Conserva anche i file in `missions/scostamenti/` e il registro guida nella cartella multimediale. La [registrazione completa](telemetro-lidar.md#registrazione-completa-da-riproduzione) documenta le associazioni. La [copia della giornata](prove-anello-2026-12-17.md#copia-su-windows) verifica i contenuti tramite SHA-256.

Sincronizza da **Registrazioni** sull'HP e scarica anche MKV e JSONL prima di riavviare un Raspberry con overlay temporaneo. [Analisi su Windows](../Visione/README_Visione.md). La funzione è passiva, senza interventi di arresto per gli ostacoli. Esegui le verifiche di acquisizione in condizioni controllate e senza persone nella traiettoria.
