# Visione sul computer Windows

Laboratorio offline per le registrazioni del Rover. Non apre le camere e non invia comandi. Eseguire i comandi PowerShell dalla cartella `Visione`.

## Interfaccia di analisi

Aprire [Analisi.html](WEB/Analisi.html) in Chrome o Edge con un doppio clic. Funziona offline. Scegliere la sessione dal menu Registrazione. All’apertura la confidenza minima è 50% e la conferma richiede 2 fotogrammi consecutivi. I valori restano invariati passando da un video all’altro.

- Regolare la confidenza dal 30% al 100%. Il filtro usa il punteggio salvato nel CSV, inclusa la soglia selezionata. Sotto il 30% occorre una nuova inferenza con soglia più bassa.
- Scegliere da 1 a 10 fotogrammi consecutivi. Con 1 ogni riquadro sopra soglia è subito confermato. Con 2 il primo è giallo tratteggiato (provvisorio 1/2), il secondo diventa rosso se associato al precedente. La conferma decorre dal fotogramma che raggiunge il minimo.
- Le tacche rosse indicano almeno una conferma, le gialle solo rilevamenti provvisori. Disattivare Mostra provvisori per escluderli dai riquadri, dalle tacche e dai salti Precedente e Successivo. Il riepilogo continua a contare entrambi i gruppi, una volta per fotogramma.
- Usare i pulsanti ai lati di Play per avanzare o arretrare di un fotogramma. Fuori dai cursori e dai menu si possono usare spazio e le frecce. Deselezionare Riquadri per osservare la scena senza etichette.

Il filtro ricalcola l’intera sequenza in ordine di fotogramma anche se il video è in pausa. Associa i riquadri di due immagini adiacenti per sovrapposizione (IoU almeno 0,30, parametro sperimentale). Dà priorità alle coppie con maggiore sovrapposizione e usa ciascun riquadro una sola volta. Se manca la corrispondenza, il conteggio riparte da 1 al prossimo rilevamento. In modalità Tutti due fotogrammi con lo stesso tempo nel CSV restano distinti.

Con movimenti rapidi o persone sovrapposte questa associazione può interrompersi o scambiare le persone. La conferma indica persistenza nel video e non garantisce l’identità o la presenza reale. La prova è offline. Per verificare la logica con Node.js eseguire `node --test conferme.test.js simulazione.test.js tracking.test.js posture.test.js`.

### Configurazioni dei filtri (fase 6.6)

1. Impostare i filtri. Aprire **Configurazioni dei filtri** in alto, inserire un nome e premere **Salva filtri attuali**. Usare lo stesso nome per aggiornare un profilo, previa conferma.
2. Scegliere una configurazione e premere **Carica**. **Predefinita** ripristina le impostazioni iniziali. Il caricamento mantiene il video selezionato e la posizione del lettore.
3. Aprire **Confronta due configurazioni** e scegliere A e B. Si possono usare anche **Filtri attuali** e **Predefinita**. La tabella evidenzia le differenze sulla registrazione selezionata senza applicare i profili al lettore. Cambiando registrazione il confronto si aggiorna.
4. **Esporta JSON** scarica tutti i profili salvati in un unico file. **Importa JSON** aggiunge i profili nuovi e conserva quelli con nome già presente. Per eliminare un profilo selezionarlo e confermare **Elimina**.

I profili conservano confidenza, conferme consecutive, FPS, classi, posture, articolazioni, tracking, durata della memoria, riquadri e visibilità dei provvisori. Video, velocità e tempo di riproduzione restano indipendenti. Il browser memorizza i profili localmente. Cambiando percorso di Analisi.html, browser o profilo utente potrebbero non essere disponibili. Usare il JSON come copia portatile. Se il salvataggio locale è bloccato, esportare prima di uscire.

Il confronto conta i campioni con perdita di almeno una traccia e gli eventi di recupero ID. Più recuperi possono riferirsi allo stesso ID. La quota di conferme dipende dal numero di campioni analizzati e dalle classi selezionate. Per confrontare due soglie lasciare invariati gli altri filtri. Le conferme non misurano da sole l’accuratezza.

### Postura · YOLO Pose (fase 6.5)

Sotto il video aprire **Classi da mostrare → Persone** e usare **YOLO Pose · Ogni 3 fotogrammi**. All’apertura sono selezionate tutte le posture. **Mostra articolazioni** disegna i punti affidabili e i segmenti in azzurro. Spegnere il filtro ripristina la vista delle persone senza informazioni sulla postura. La memoria del tracking conserva l’ultimo riquadro confermato. La traiettoria del Rover resta da implementare.

La pagina parte con Pose spenta, 5 FPS simulati, soglia 50%, due campioni consecutivi e tracking con memoria di un secondo. La spunta usa la prima stima con presenza sopra soglia e poi una ogni tre campioni analizzati. Una pausa senza persone azzera la sequenza. Tra le stime la pagina mantiene la postura per sovrapposizione dei riquadri, mostra la sua età e omette le articolazioni sui nuovi campioni. **Analisi dettagliata** usa ogni campione, come i profili precedenti salvati con Pose attiva. I profili conservano la cadenza. La spunta locale non modifica il Raspberry.

Lo script offline analisi_pose.py stima le articolazioni su ogni immagine del MKV. Il programma associa ogni posa a un solo riquadro persona del CSV per sovrapposizione (IoU minima 0,30). Una posa senza riquadro persona non genera un nuovo rilevamento. La percentuale sul video è la confidenza del rilevatore di persone. I contatori delle posture includono solo le nuove stime sui campioni sopra soglia prima della conferma temporale. Le spunte filtrano le persone prima del tracking, quindi possono interrompere una traccia o cambiarne l’ID.

Le etichette sono stime geometriche sperimentali in 2D. Su ciascun lato servono spalla, anca, ginocchio e caviglia con punteggio almeno 0,50. La logica in posture.js considera inclinazione del busto, angolo del ginocchio, orientamento degli arti e altezza dell’anca rispetto alla caviglia. Se nessun lato è classificabile, i lati discordano o manca la posa, la persona resta visibile come **Indeterminata** con le impostazioni iniziali. Prospettiva, occlusioni e scorci possono alterare la stima.

Per una nuova sessione preparare prima il CSV con analisi_classi.py. I pesi già presenti su questo PC sono esclusi da Git. Per ripristinarli in un ambiente nuovo usare il comando seguente.

```powershell
curl.exe -fL https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n-pose.pt -o modelli/yolo11n-pose.pt
```

Per estrarre le articolazioni e aggiornare la pagina eseguire dalla cartella Visione, adattando il percorso.

```powershell
.\.venv\Scripts\python.exe analisi_pose.py registrazioni/gggggggggggggg_1797434350
.\.venv\Scripts\python.exe prepara_interfaccia.py
```

I risultati locali sono in `risultati/<sessione>/pose.json`. Senza pose compatibili la pagina continua a funzionare con il solo rilevatore. Per la verifica usare il fotogramma 1594 del video gggggggggggggg. Con soglia 50%, due conferme e tutti i fotogrammi, la stima è **In piedi**. Le altre tre posture sono state verificate soltanto con coordinate sintetiche. Restano da validare con esempi reali. Nessun uso per la guida o l’arresto.

### Tracking e memoria (fase 6.4)

Il pannello a tendina consente di disattivare il tracking e scegliere la durata da 0 a 5 secondi, a passi di 0,1 s. Il valore iniziale è 1 secondo. Il tempo è quello del CSV, indipendente dalla velocità del lettore. Due immagini con lo stesso tempo possono mostrare un’età di 0 ms.

- Il primo rilevamento confermato riceve un ID. Il sistema associa le conferme della stessa classe con IoU almeno 0,30. Preferisce le tracce continue e assegna ogni riquadro a una sola traccia.
- Dopo una mancata conferma, il riquadro arancione tratteggiato indica l’ultima posizione confermata. Non incrementa il conteggio dei rilevamenti e non predice la posizione corrente. I campioni provvisori non prolungano la memoria. Le immagini saltate dalla simulazione FPS non costituiscono nuove osservazioni.
- Una nuova conferma compatibile entro il tempo dall’ultima conferma riprende lo stesso ID. Alla scadenza il riquadro scompare, il pannello conta le tracce scadute e indica l’ultima come posizione incerta. Zero secondi disabilita il recupero dopo una perdita. Una traccia scaduta non viene riutilizzata e non dimostra che l’area sia libera.
- **Vai alla prossima perdita** salta alla prima immagine senza conferma di una traccia. Per provare il recupero usare la sessione gggggggggggggg, solo persone, 60%, due fotogrammi, tutti gli FPS e memoria di 1 s. Al fotogramma 231 si perde la conferma, al 233 torna l’ID 1.

Gli ID sono locali al video e alla configurazione. Il calcolo riparte dall’inizio quando si cambiano i filtri. I salti a parità di impostazioni conservano gli stessi ID. Movimento della camera, incroci e occlusioni possono produrre associazioni errate. Non si stima la posizione sul terreno e non si comanda il Rover.

### Classi da mostrare (fase 6.3)

Sotto il video selezionare le classi di interesse. Il pulsante **Solo persone** ripristina la selezione iniziale. Le spunte si mantengono quando si cambia video. La soglia e il numero di campioni consecutivi sono comuni a tutte le classi. La conferma richiede riquadri della stessa classe. Le spunte aggiornano riquadri, salti, statistiche e confronto FPS, senza rieseguire il modello.

Il numero accanto a ogni classe conta i fotogrammi originali con almeno un riquadro di quella classe sopra soglia prima del filtro temporale. Zero indica nessun rilevamento alla soglia scelta. Dati assenti indica una sessione elaborata solo per le persone. Il menu comprende persona, cane, gatto, uccello, pecora, auto, bicicletta, moto, camion e autobus. Le altre classi restano nei CSV e sono escluse dal menu e dai conteggi. Per cambiare i gruppi o le etichette intervenire in classi.js.

Per una nuova sessione eseguire dalla cartella Visione i due comandi seguenti adattando il percorso.

```powershell
.\.venv\Scripts\python.exe analisi_classi.py registrazioni/Filare_1_1797434167
.\.venv\Scripts\python.exe prepara_interfaccia.py
```

Il primo comando esamina un fotogramma alla volta con YOLO11n a soglia 0,30 su CPU e salva tutte le classi in risultati/<sessione>/classi.csv. Mantiene i precedenti rilevamenti.csv e persone.mp4. Il secondo sceglie il CSV più recente di ogni sessione. Se si riesegue solo sequenza.py si torna ai dati della sola persona per quella sessione.

Durante la prova Windows del 16 dicembre 2026 su entrambi i video, psutil ha riportato un picco di memoria residente del processo di circa 301 MiB. La misura comprende Python, librerie, decodifica e modello. Esclude il browser e gli altri servizi. Sul Raspberry ripetere la misura con lo streaming attivo. I nomi delle classi sono ipotesi del modello. Nel video gggggggggggggg al fotogramma 513 una vite viene classificata come cavallo.

### Simulazione FPS (fase 6.2)

Il confronto è richiudibile a fondo pagina e viene calcolato solo quando aperto.

Il menu **FPS simulati** e i pulsanti nella tabella selezionano 1, 2, 5, 10, 15 o 30 FPS. All’apertura sono selezionati **5 FPS**. Scegliere **Tutti** per la modalità della fase 6.1. Il controllo della velocità del lettore modifica solo la riproduzione.

Per ogni frequenza la simulazione parte dal primo fotogramma e usa la prima immagine disponibile a partire da ogni scadenza, secondo i millisecondi del CSV. Se più immagini hanno lo stesso orario usa la prima. Salta le scadenze perse senza duplicare immagini. Con tempi irregolari i campioni effettivi possono essere meno di quelli nominali, anche a 30 FPS.

La conferma usa solo campioni consecutivi selezionati. Un campione elaborato senza corrispondenza interrompe la sequenza. I fotogrammi saltati non la interrompono. Tra due campioni appare l’ultimo risultato con la sua età. Il riquadro può risultare spostato se il soggetto si muove. Le tacche e i salti tra i rilevamenti puntano ai campioni realmente selezionati.

La tabella confronta tutte le sessioni con la stessa soglia e lo stesso numero di conferme. Mostra la quota di campioni con almeno una conferma e il tempo dal primo fotogramma alla prima conferma. Con **Tutti** i tempi ripetuti possono dare 0 ms. La quota dipende anche dalla durata della presenza nella scena. Questi dati non misurano accuratezza, tempo di inferenza o prestazioni del Raspberry. La simulazione riutilizza i CSV senza eseguire YOLO.

### Aggiornare le anteprime

Dopo aver elaborato una nuova sessione con sequenza.py, chiudere la pagina, eseguire il comando seguente e riaprire la pagina.

```powershell
.\.venv\Scripts\python.exe prepara_interfaccia.py
```

Il comando prepara risultati/sessioni.js e un’anteprima H.264 senza riquadri per sessione. Richiede un unico file *-video.mkv e il relativo CSV nella cartella dei risultati della stessa sessione. Il lettore abbina i riquadri per indice anche quando due fotogrammi hanno lo stesso tempo. L’anteprima usa intervalli uniformi con velocità adattata alla durata del CSV. Il tempo mostrato proviene dal CSV. Per misure temporali usare gli originali.

## Ambiente

Su questo computer l’ambiente è già pronto. Per ricrearlo con Python 3.12 su Windows usare una cartella .venv nuova.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
curl.exe -fL https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt -o modelli/yolo11n.pt
Get-FileHash modelli/yolo11n.pt
```

SHA-256 della copia provata il 16 dicembre 2026 con Python 3.12.5 su Windows

```text
0EBBC80D4A7680D14987A577CD21342B65ECFD94632BD9A8DA63AE6417644EE1
```

Ambiente, cache, pesi, filmati e risultati restano locali. Le versioni in requirements.txt riguardano Windows. Valutare separatamente dipendenze, licenze e prestazioni prima di distribuire il software sul Rover.

## Prova di OpenCV e YOLO11n

```powershell
.\.venv\Scripts\python.exe analisi_video.py
```

Usa il campione bus.jpg incluso in Ultralytics. La prova locale ha restituito quattro rilevamenti della classe persona in `risultati/prova_yolo.jpg`. Il modello usa la CPU, dimensione di ingresso 640 e soglia 0,30. Questo controllo verifica la pipeline. La qualità nel vigneto resta da misurare.

## Prima registrazione

Conservare ogni sessione in una sottocartella diversa di `registrazioni`, insieme al JSON della missione e al LiDAR se disponibile. Per leggere solo il primo fotogramma e produrre `risultati/video_primo_frame.jpg` eseguire il comando seguente adattando il percorso. Una nuova prova con lo stesso nome sostituisce il JPG.

```powershell
.\.venv\Scripts\python.exe analisi_video.py ".\registrazioni\giro1\video.mkv"
```

## Analisi completa di una sessione

Mantenere insieme i file scaricati con lo stesso prefisso e le estensioni .json, -video.mkv e -lidar.jsonl. Questa prova usa solo il video e il conteggio dei fotogrammi nel JSON. Esempio per la prima sessione analizzata

```powershell
.\.venv\Scripts\python.exe sequenza.py registrazioni/gggggggggggggg_1797434350
```

L’analisi usa YOLO11n su ogni fotogramma e verifica il conteggio con capture.video.frames. In risultati/<sessione>/ ricrea persone.mp4 e rilevamenti.csv. Il CSV contiene una riga per riquadro o una riga vuota nei campi di rilevamento quando il modello non trova persone. I fotogrammi partono da 1. Le coordinate sono pixel dal bordo superiore sinistro. Il tempo in millisecondi è relativo al video letto da OpenCV e può ripetersi. Usare il numero di fotogramma per identificare la singola immagine. L’inferenza esclude lettura ed esportazione.

Il video annotato usa una cadenza costante calcolata dalla durata. Per la sincronizzazione LiDAR conservare i PTS dell’MKV originale. Il numero di immagini con riquadri non misura l’accuratezza. Per avanzare di un fotogramma in VLC mettere in pausa e premere E.

## Copia compressa facoltativa

```powershell
.\.venv\Scripts\python.exe comprimi.py ".\registrazioni\giro1\video.mkv"
```

FFmpeg crea `video_h264.mp4` accanto al file originale e rifiuta di sovrascrivere una copia esistente. Converte solo la prima traccia video in H.264 con CRF 20, mantenendo la risoluzione e senza imporre una frequenza costante. La dimensione dipende dal movimento e dai dettagli. La conversione sul PC riduce lo spazio della copia solo dopo il trasferimento. Per risparmiare traffico dal Rover occorrerebbe creare la copia a bordo prima del download.

Per la prima valutazione usare il MKV originale. Verificare dettagli, rilevamenti e tempi prima di sostituirlo con una copia per l’analisi. Per la sincronizzazione con il LiDAR consultare la [guida video](../docs/video-telemetria-e-rete.md#video-dal-vivo-e-registrazioni-al-16-dicembre-2026).

## Fase 7 · Misure sul Raspberry Pi 4

Eseguire esclusivamente a Rover fermo, senza guida, Riproduzione e registrazioni. La prova non avvia né arresta servizi, camere o motori. Legge i due MKV in missions/media e verifica gli SHA-256 prima del test. Richiede la connessione SSH già configurata a Terminator-Tailscale, Python 3 con venv, spazio disponibile e accesso a PyPI sul Raspberry al primo avvio. Le versioni del file requirements.txt riguardano il PC.

I due modelli ONNX sono già esportati sul PC in modelli/ e sono esclusi da Git. Per rigenerarli dai pesi .pt usare nella cartella Visione i comandi seguenti. L’esportazione usa opset 17, forme statiche e nessuna quantizzazione.

```powershell
.\.venv\Scripts\python.exe -m pip install --target .cache/onnx_tools --no-deps onnx onnxruntime protobuf ml_dtypes flatbuffers packaging typing_extensions
$env:PYTHONPATH = (Resolve-Path .cache/onnx_tools).Path
.\.venv\Scripts\python.exe esporta_benchmark.py
```

Dalla cartella Visione in PowerShell eseguire il comando seguente. OpenSSH chiede la password direttamente nel terminale.

```powershell
.\.venv\Scripts\python.exe avvia_benchmark.py --limit 120
```

Il programma invia lo script, il file con gli hash e i due modelli ONNX nella cartella dedicata `~/.local/share/terminator-vision-bench`. Crea un ambiente isolato e installa le dipendenze in tale ambiente se assenti. Il filesystem overlayroot può perdere i file al riavvio. Lo script ricrea l’ambiente se manca. Per eseguire entrambi i video per intero usare `--limit 0`. I log del PC sono in `risultati/benchmark_pi`. Il programma richiede una chiave host SSH già verificata. Non salva password.

La prima prova esegue YOLO11n, la seconda esegue YOLO11n e YOLO11n Pose in serie. Entrambe usano CPU, ONNX Runtime con due thread per sessione e ingresso FP32 640×480, senza attesa tra immagini. Tre immagini iniziali di riscaldamento sono escluse. Gli FPS misurano lettura, decodifica e predizione. Non comprendono il browser, l’associazione delle pose, il tracking o la rete. Il 95° percentile esprime il tempo per fotogramma in millisecondi. L’opzione `--limit` usa i primi N fotogrammi di ciascun MKV.

La CPU del processo usa 100% per core, la CPU di sistema 100% per l’intero dispositivo. La RAM RSS è campionata circa ogni due secondi, insieme alla memoria disponibile e alla temperatura della zona termica 0. I picchi tra campioni possono sfuggire. Limiti prudenziali della prova a 80 °C o meno di 200 MiB disponibili. Le righe result riportano i riepiloghi per video. Le prove su Windows servono unicamente a verificare lo script.

### Prima misura reale del 16 dicembre 2026

Raspberry Pi 4 Model B Rev 1.5, aarch64, 4 core, 3.789 MiB di RAM, Python 3.13.5, ONNX Runtime 1.32.0, OpenCV 5.1.0, priorità nice 10. Servizio terminator-rover attivo alla partenza. Nessuno streaming WebRTC avviato per la prova. MKV con SHA-256 uguali alle copie Windows. Primi 120 fotogrammi per video e configurazione. Il carico termico delle prove precedenti contribuisce alla temperatura iniziale delle successive.

| Modello | Video | FPS | CPU sistema media | Picco RSS MiB | Max °C | P95 ms |
|---|---|---:|---:|---:|---:|---:|
| YOLO11n | gggggggggggggg | 1,981 | 53,1% | 158,2 | 44,8 | 521,9 |
| YOLO11n | Filare_1 | 1,988 | 53,2% | 158,3 | 46,3 | 524,0 |
| YOLO11n + Pose | gggggggggggggg | 0,936 | 52,1% | 215,2 | 49,2 | 1091,1 |
| YOLO11n + Pose | Filare_1 | 0,937 | 52,1% | 215,2 | 50,1 | 1090,9 |

I quattro controlli finali di vcgencmd hanno restituito throttled=0x0. La memoria disponibile minima campionata è stata 2.472 MiB. Il test copre brevi sequenze offline e non dimostra prestazioni sostenute in guida. I risultati locali sono in risultati/benchmark_pi/20261216-201420.log. Per rigenerare i CSV usare `.\.venv\Scripts\python.exe riepilogo_benchmark.py risultati/benchmark_pi/20261216-201420.log`.

### Fase 7.1 · Thread, risoluzione e Pose condizionale

La prova usa 640×480 con tre thread per prima, poi 640×480, 416×320 e 320×256 con due thread e infine 416×320 con tre. Il numero di thread limita il parallelismo interno di ONNX Runtime. Non riserva core esclusivi, non fissa la RAM e non cambia i servizi del Rover. Le immagini 4:3 vengono ridimensionate e completate con bande di 4 o 8 pixel sopra e sotto alle due risoluzioni minori.

In modalità `--matrix` il rilevatore viene eseguito su ogni immagine. Si avvia Pose solo se almeno una persona supera o raggiunge il 50% dopo la soppressione dei duplicati, senza attendere la conferma temporale. Entrambi i modelli sono residenti. Il filtro del benchmark è indipendente dai profili della pagina HTML. Nessuna modifica alla guida o allo streaming.

I comandi seguenti si eseguono su Windows dalla cartella Visione con le dipendenze ONNX della fase 7. Esportare i modelli mancanti prima di trasferirli. Per il benchmark remoto occorre il Rover fermo, senza guida o registrazioni. L’ultimo comando richiede il log della sessione da analizzare.

```powershell
$env:PYTHONPATH = (Resolve-Path .cache/onnx_tools).Path
.\.venv\Scripts\python.exe esporta_benchmark.py
.\.venv\Scripts\python.exe avvia_benchmark.py --matrix --limit 120
.\.venv\Scripts\python.exe riepilogo_benchmark.py risultati/benchmark_pi/20261216-203702.log
```

Per ripetere sul PC il controllo di qualità usare nello stesso ambiente i comandi seguenti. La verifica della postura usa anche Node.js e le regole della pagina di analisi.

```powershell
.\.venv\Scripts\python.exe verifica_risoluzioni.py
.\.venv\Scripts\python.exe qualita_benchmark.py
.\.venv\Scripts\python.exe verifica_pose_benchmark.py
```

Per ogni formato, sul PC si considerano i 776 fotogrammi di riferimento con la persona, i 3.127 apparentemente vuoti e si escludono le 69 transizioni della fase 6. Per la persona si considerano i riquadri più alti di 150 pixel dopo il ritorno alle coordinate originali. Una conferma richiede una sovrapposizione IoU almeno 0,30 con un riquadro persona nel fotogramma precedente. Questo conteggio serve solo a confrontare i tre formati sullo stesso materiale, senza validare altre posture o scenari. La misura di velocità del Pi è separata dai controlli sul PC.

Sul Rover il 16 dicembre 2026 la directory scrivibile /media/root-rw era su tmpfs e la cartella missions/media risultava sul filesystem overlay. Le modifiche nello strato temporaneo possono andare perse al riavvio. Conservare le registrazioni e gli allegati importanti anche fuori dall’overlay. Non è stato modificato il sistema di protezione.

### Fase 7.2 · Obiettivo di 5 FPS con tre core

Il comando seguente esegue solo prove offline sul Pi fermo. Richiede le registrazioni originali e i due modelli ONNX da 320×256. Il programma riutilizza i pesi sul Pi quando gli SHA-256 corrispondono. Il rapporto si genera indicando il log della nuova prova.

```powershell
.\.venv\Scripts\python.exe avvia_benchmark.py --fase72 --limit 120
.\.venv\Scripts\python.exe riepilogo_benchmark.py risultati/benchmark_pi/20261216-210406.log
```

- OpenCV riduce l'intero fotogramma da 640×480 a 320×240 e aggiunge 8 righe grigie sopra e sotto. Rimane il 25% dei pixel della scena. I dettagli piccoli possono andare persi.
- Il valore predefinito di `benchmark_pi.py` è tre thread per inferenza. Le fasi 7 e 7.1 continuano a specificare i valori storici. La fase 7.2 limita anche l'affinità Linux del processo a tre core condivisi. Gli altri servizi mantengono le proprie impostazioni. Nessuna riserva di RAM.
- YOLO11n analizza ogni immagine. Con Pose attiva, la prima presenza al 50% o più avvia Pose subito, poi ogni 1, 2 o 3 immagini con presenza continua. Un'immagine senza persone o il cambio video azzera il contatore. Il conteggio vale per l'intera immagine, senza distinzione di ID. La quarta prova usa solo il rilevatore.
- La prova elabora senza pause i primi 120 fotogrammi di ciascun video. Un tempo superiore a 200 ms eccede il budget di una singola immagine a 5 FPS. La media può superare 5 FPS anche quando alcuni fotogrammi richiedono più tempo. Non si valutano la regolarità di acquisizione live o la qualità delle posture tra due aggiornamenti.

[Misure sul Raspberry Pi 4 del 16 dicembre 2026](misure-raspberry.md). Con una persona, Pose ogni tre immagini porta a 6,077 FPS medi, con 40 elaborazioni su 120 oltre i 200 ms. Il solo rilevatore raggiunge 8,640 FPS e resta entro 138,8 ms. Nessun test live eseguito. Per valutare una cadenza regolare occorre misurare separatamente il tempo di pubblicazione dei riquadri e quello di aggiornamento delle posture.

### Fase 7.3.1 · Telemetro LiDAR offline

Apri **Telemetro LiDAR · vista anteriore** sotto il video di Analisi.html. Seleziona un punto azzurro per mettere in pausa e leggere distanza radiale, componente in avanti, scostamento laterale, angolo, età e confidenza grezza del sensore. Il centro in basso è il LiDAR. La scala di visualizzazione non certifica la portata. **Prossimo ritorno** cerca il primo fotogramma successivo con nuovi punti visibili. Il comando non segue un oggetto specifico.

Per preparare i dati, tieni nella stessa cartella il JSON missione e gli allegati con lo stesso nome base e suffissi `-video.mkv` e `-lidar.jsonl`. Esegui `.\.venv\Scripts\python.exe prepara_interfaccia.py` sulle sessioni già analizzate. Il file generato `risultati/<sessione>/telemetro.js` contiene i PTS originali del video e i pacchetti riferiti a capture.video.time_origin. Il tempo mostrato dal lettore è relativo al primo frame. La mappa usa i 125 ms precedenti il PTS del fotogramma incluso, ±90° e distanze oltre 80 mm, senza compensare il movimento del Rover. Sono tempi di ricezione sul Raspberry. La posizione precisa della camera rispetto al LiDAR resta da calibrare.

Nella registrazione Disteso_Lontano il primo PTS è 280 ms. Tra i frame 360 e 780 inclusi (PTS da 12,44 a 26,68 s), 2.395 pacchetti contengono 28.193 campioni anteriori con distanza zero. Nessuna distanza del soggetto è ricavabile da questi campioni. Un mancato ritorno non dimostra l'assenza di ostacoli.

### Fasi 7.3.2–7.3.14 · Registrazioni nel vigneto

Per il telemetro dal vivo, i dati di guida e la sincronizzazione consulta la [guida LiDAR](../docs/telemetro-lidar.md). Per scaricare la giornata leggi [procedura e risultati del 17 dicembre](../docs/prove-anello-2026-12-17.md). Il programma locale `scarica_giornata.py` verifica SHA-256 anche nelle cartelle rinominate. Consulta l’[indice delle prove](registrazioni/README_registrazioni.md). Le registrazioni restano sul PC, escluse da Git.

Per la prima analisi apri `registrazioni/Anello_2026-12-17_16-45-12_PWM60/`. Il CSV guida condiviso comprende quattro segmenti. Seleziona il terzo. Per OpenCV mantieni nella stessa cartella il JSON e i file con suffissi `-video.mkv` e `-lidar.jsonl`. Il registro `replay_*.jsonl` contiene la guida. Quello `.sensori.jsonl.gz` conserva GPS, IMU e raggi. La prima riproduzione grafica congiunta è disponibile per questo segmento.

### 7.3.15 · Riproduzione grafica offline

Apri [Analisi guida](WEB/Analisi_guida.html) in Chrome dal disco locale. Questa prima versione è dedicata al segmento delle 16:45:12 con slider al 60%. Non usa rete, mappe esterne o comandi di guida. Su questo PC i dati sono già pronti. Per rigenerarli dalla cartella Visione con Python e `imageio-ffmpeg` esegui

```powershell
.\.venv\Scripts\python.exe -B prepara_guida.py
```

Serve la cartella originale organizzata come indicato sopra. Il comando crea copie per il browser in `risultati/guida_164512/`, escluse da Git. Conserva gli originali. I JPEG sono raggruppati in blocchi da 48 immagini per evitare di caricare l’intero video in memoria.

- Spazio avvia o sospende. Le frecce sinistra e destra avanzano di un fotogramma alla volta. Puoi trascinare il cursore sul grafico, impostare la velocità o digitare il numero di frame e premere Invio.
- **Prossima svolta** cerca il prossimo ingresso nello stato `turning` della memoria LiDAR. Dopo l’ultimo riparte dal primo. Le bande viola rappresentano questo stato, non tutte le curve della traccia.
- **Segui Rover** ingrandisce la mappa locale con nord in alto. Il marker indica l’ultimo FIX valido dell’antenna. La vista LiDAR è centrata sul sensore, 43 cm più avanti, con prua in alto. I punti sono i ritorni degli ultimi 150 ms. I filari verdi e la mezzeria tratteggiata rappresentano il modello locale su ±6 m. Le linee viola e gli estremi arancioni vengono dal CSV.
- Il tempo di riferimento è il PTS originale più l’origine della camera. Il video va dal primo all’ultimo fotogramma. A parità di PTS le frecce distinguono le immagini. Il player mostra l’ultimo campione disponibile entro 400 ms per la guida, 350 ms per gli scarti, 500 ms per la prua e 1,5 s per il FIX. Le soglie servono alla visualizzazione. Un trattino indica un dato assente o scaduto.
- Il grafico usa il CSV degli scostamenti. Controlla se l’RTK è diretto o interpolato. Il registro guida e il CSV hanno cadenze indipendenti. La sincronizzazione temporale non certifica l’accuratezza geometrica.

### 7.3.16 · Persone, ostacoli e inversioni delle 16:45

In Analisi guida il frame **443** mostra riquadro, postura e un ritorno a prua. Il **1500** permette di verificare un candidato a retro. Il raggruppamento di `corsia_guida.js` riprende il telemetro dal vivo con qualità minima zero, margine laterale 35 cm, estensione longitudinale 50 cm e distanza di unione 40 cm. La stima viene ricalcolata sui raggi disponibili al tempo del fotogramma. Può differire dal CSV a 5 Hz. I pallini rossi sono indipendenti dalla camera. Senza corsia o in svolta la segnalazione è sospesa. I 204 frame senza ritorni utilizzabili non dimostrano che il percorso fosse libero.

Le due spunte video visualizzano risultati indipendenti di YOLO11n e YOLO11n Pose. La prova offline usa 320 × 256 con proporzioni conservate, 5 Hz e soglia 50% senza conferma temporale o tracking. L'età è quella dell'ultima inferenza sul video. Il tasto **Prossima persona** passa al primo rilevamento dopo un intervallo superiore a un secondo. Su 3.017 campioni 369 hanno almeno un riquadro YOLO e 434 almeno una rilevazione Pose. Non sono conteggi di persone distinte.

L'orizzonte artificiale ha tacche ogni 5°. La linea ruota in senso opposto al rollio e scende con pitch positivo. Per il giro delle 16:45 la vista usa il roll del sensore come beccheggio e il pitch come rollio, in base al confronto con il video. «Assi originali» ripristina i dati grezzi. La prua resta invariata. Verso e zero richiedono verifica fisica.

In «Analisi del giro» usa i pulsanti a 01:07.20 e 08:35.76 per verificare la collinetta e il ritorno LiDAR prima della seconda inversione. Vedi [diagnosi 7.3.16.1](../docs/prove-anello-2026-12-17.md#73161--seconda-inversione).

Dopo `prepara_guida.py` esegui questi comandi per rigenerare i risultati locali con i pesi in `modelli/`. La sintesi nell'HTML è specifica di questa prova.

```powershell
.\.venv\Scripts\python.exe -B persone_guida.py
.\.venv\Scripts\python.exe -B verifica_guida.py
```

Il secondo comando salva `risultati/guida_164512/verifica.json`. Le terne `abs_cm` sono mediana, 95° percentile e massimo in centimetri. Vedi [risultati e limiti](../docs/prove-anello-2026-12-17.md#inversioni).

### 7.5.1 · Visione USB 1 in osservazione

Prova da terminale, separata dalla guida. Con Rover fermo e trazione disabilitata, verificare che USB 1 sia la Emeet anteriore a 640×480. Usare l'ambiente del benchmark con OpenCV, NumPy, psutil e ONNX Runtime, il modello locale `modelli/yolo11n-320.onnx` e `modelli/benchmark.json`. Dalla cartella Visione sul Raspberry eseguire

```bash
python3 -B visione_live.py --secondi 30
```

Il programma interroga `http://127.0.0.1:8081/snapshot` fino a 5 volte al secondo. YOLO11n usa tre thread ONNX, ingresso 320×256 con bande e confidenza minima 50%. Pose resta spenta. I riquadri sono in pixel sul fotogramma originale. Per confermare un ID servono due osservazioni consecutive con sovrapposizione IoU almeno 0,30 entro 400 ms. Dopo una perdita si conserva l'ultimo riquadro fino a un secondo e si richiedono due nuove osservazioni. Gli ID sono associazioni geometriche temporanee.

L'uscita JSONL riporta stato, ora della richiesta, latenza richiesta–risultato, CPU e RAM con totali, temperatura e riepilogo FPS. La latenza esclude il tempo precedente alla richiesta. L'età del riquadro si riferisce ai campioni elaborati. Immagini identiche consecutive, mancanti o illeggibili danno stato sconosciuto. La freschezza alla sorgente resta da verificare. Valgono le soglie del benchmark di 80 °C e 200 MiB liberi.

Prova su PC con server HTTP locale e fotogrammi registrati. In dieci richieste, otto immagini elaborate e due anomalie introdotte e segnalate. Da collaudare sulla Emeet con gli altri servizi del Pi attivi. Nessun comando di arresto o movimento.

### 7.5.2 · Interfaccia video offline

Apri [Visione persone](WEB/Visione_live.html) da disco oppure scegli «Visione USB 1» nell'[indice](WEB/index.html). La pagina usa esclusivamente file locali. Scegli una prova e usa i pulsanti per saltare alla conferma successiva, al rilevamento provvisorio o alla perdita. Dopo l'ultimo evento si riparte dal primo. I pulsanti ±0,2 s avanzano o arretrano di un periodo di analisi. Le spunte cambiano soltanto la visualizzazione.

Il verde indica la conferma, l'azzurro un rilevamento provvisorio e l'arancione l'ultima posizione nota. Gli ID vengono ricalcolati per ogni video. Il conteggio esclude i provvisori e le posizioni in memoria. Sulla barra temporale prevale il verde se più stati coincidono.

Per rigenerare i dati dalla cartella Visione esegui `.\.venv\Scripts\python.exe -B prepara_visione_live.py` con i quattro MKV, il modello ONNX e le dipendenze del benchmark. Le anteprime H.264 in `risultati/visione_live/` seguono i tempi originali a 25 FPS. YOLO11n e il tracking della 7.5.1 elaborano un fotogramma ogni cinque sulle anteprime. La conversione può influire sui risultati. La simulazione non riproduce i ritardi USB o di rete.

| Prova | Campioni con almeno una conferma | Campioni elaborati |
|---|---:|---:|
| Persona | 128 | 313 |
| Filare 1 | 0 | 361 |
| Manichino disteso | 28 | 203 |
| Anello 16:45 | 333 | 3.017 |

Per stimare falsi allarmi e mancate rilevazioni occorre annotare il soggetto visibile in ogni campione. Questi conteggi includono anche i periodi in cui il soggetto può essere fuori campo.

### 7.5.3 · Monitoraggio delle prestazioni

Apri [Visione persone](WEB/Visione_live.html#monitor). I cinque grafici condividono il tempo di elaborazione. Clicca sul grafico o trascina il cursore per leggere un intervallo. La CPU di sistema è espressa rispetto al 100% complessivo. La CPU del processo è in core equivalenti rispetto ai processori logici disponibili sul dispositivo. La RAM di sistema è il totale meno la memoria disponibile. Il processo riporta la memoria residente (RSS). Una temperatura assente appare come dato non disponibile.

- **PC** — Rigenera con `prepara_visione_live.py`. Ogni intervallo comprende fino a dieci campioni elaborati senza attese. Gli FPS misurano il lavoro svolto per secondo, compresa la lettura del filmato. La latenza media misura la chiamata al rilevatore. Il cursore segue il video e consente di tornare al primo campione dell'intervallo. Il video resta campionato a 5 Hz.
- **Pi 4 del 16 dicembre** — Esegui `python prestazioni_pi.py` dalla cartella Visione per importare il CSV locale `risultati/benchmark_pi/20261216-210406-sample.csv`. Le due prove senza Pose coprono 120 immagini ciascuna. Il tempo per immagine include la lettura ed è stimato dalla differenza fra due tempi cumulativi divisa per il numero di immagini elaborate nell'intervallo.
- **Registro USB 1** — A Rover fermo, con i prerequisiti della 7.5.1, usa `python3 -B visione_live.py --secondi 30 > prova-usb1.jsonl` sul Pi. Scegli un nome nuovo per ogni prova. Copia il registro sul PC e usa «Apri registro JSONL». I nuovi eventi risorse chiudono intervalli di circa un secondo. Gli FPS escludono le immagini inutilizzabili dal conteggio e includono il tempo perso. Il grafico usa `inference_ms` per YOLO. Il registro conserva anche `latency_ms` dalla richiesta al risultato. I vecchi registri USB privi dei tempi richiesti non sono compatibili.

Il benchmark Pi e il registro importato hanno un cursore indipendente dal video. La pagina legge file locali. La verifica con la Emeet sul Pi resta per la 7.5.4.

### 7.6.1 · Sincronia video e LiDAR offline

Il collaudo USB 1 sul Raspberry (7.5.4) è rinviato. Da Visione esegui `.\.venv\Scripts\python.exe -B sincronia_visione.py` dopo aver preparato Analisi guida e persone_guida.py. Il CSV in `risultati/guida_164512/sincronia_visione.csv` usa i PTS originali e i riquadri YOLO di Analisi guida, distinti dalle conferme con tracking delle anteprime 7.5.2.

Per ogni PTS considera solo i pacchetti già ricevuti rispetto a capture.video.time_origin. Conserva l'ultima misura per mezzo grado, inclusi i valori nulli. Conta i ritorni oltre 80 mm entro 150 ms nel settore esplorativo ±30° dalla prua. Il campo visivo reale della Emeet resta da misurare. I tempi di ricezione non misurano il ritardo fisico fra sensori.

Sui 3.017 campioni delle 16:45, 2.938 hanno ritorni nel settore, 58 hanno un LiDAR non recente e 21 un pacchetto recente senza ritorni validi nel settore. Sui 369 campioni con riquadri i conteggi sono rispettivamente 353, 15 e 1. La presenza contemporanea non identifica la persona né ne determina la distanza. Per il prossimo passo esaminare le lacune e l'allineamento spaziale. Conservare lo stato sconosciuto in assenza di dati utili.

### 7.6.2 · Proiezione dei raggi LiDAR sulla Emeet

Apri [Analisi guida con la proiezione](WEB/Analisi_guida.html#proiezione). La pagina parte dal fotogramma 2761 delle 16:45. La spunta «Punti LiDAR» è indipendente da YOLO e Pose. Tocca un punto giallo per mettere in pausa e leggere distanza radiale e angolo dal LiDAR. Usa i pulsanti sotto la ripresa per cambiare riferimento. I cursori modificano solo la vista corrente.

Il modello prospettico usa le scansioni di prepara_guida.py entro 150 ms sui tempi video arrotondati al millisecondo, con origine al centro dell'immagine 640×480 e pixel quadrati. Prima stima visiva con campo orizzontale 64°, asse ottico inclinato di 2,5° verso il basso, dislivello di 3 cm e altri parametri a zero. La traslazione orizzontale camera–LiDAR è ignota. I 43 cm fra antenna e LiDAR non si applicano qui. Restano da misurare ottica, distorsione, posizione relativa e ritardo di acquisizione.

Controllo visivo sulla registrazione originale. Le colonne sono pixel da sinistra. I gruppi sono stati scelti manualmente per direzione e distanza simile.

| Frame | Riferimento | Colonne dei ritorni candidati | Confronto nell'immagine |
|---|---|---|---|
| 443 | Persona a destra | 450–498 | Anche lo sfondo entra nel riquadro YOLO |
| 746 | Persona centrale | 296–342 | Riquadro 276–384 |
| 4114 | Persona a sinistra | 93–121 | Riquadro 65–143 |
| 1107 | Due pali | 224–241 e 443–451 | Assi visibili circa 238 e 452 |
| 2761 | Persona e palo a destra | 263–295 e 517–536 | Riquadro 240–314 e palo circa 532 |
| 199 | Lacuna | Nessuno | Nessun punto trascinato dal passato |

Il controllo è preliminare. L'appartenenza a un riquadro non dimostra l'identità di un ritorno. Un singolo piano LiDAR e riferimenti verticali non bastano a validare l'altezza della proiezione. Per le verifiche geometriche sintetiche esegui `node proiezione.test.js`.

### 7.6.3 · Associazione automatica in osservazione

Apri [Persone e filari](WEB/Analisi_guida.html#proiezione). Togli la spunta «Associa YOLO» per tornare ai soli punti gialli. «YOLO» controlla i riquadri e l'associazione alle persone. La classificazione dei filari usa la geometria anche se la linea di corsia è nascosta. I contatori colorati indicano punti. Nella scansione 2D i pallini rossi restano candidati ostacoli generici.

- Viola per i ritorni entro 20 cm dalla fila stimata, lungo il segmento osservato con 50 cm di margine alle estremità. Per cercare una persona nella corsia servono almeno 30 cm di separazione interna dai filari.
- Rosso per un unico gruppo compatibile con un riquadro YOLO recente (entro 200 ms). Esclusi punti condivisi da più riquadri, figure orizzontali o tagliate in verticale. I gruppi uniscono raggi distanti al massimo 25 cm fra vicini. Servono almeno tre punti, diametro 10–85 cm, dispersione radiale entro 45 cm e coerenza con posizione e dimensione apparente della figura. Senza corsia verificabile, anche in svolta, servono almeno quattro punti e criteri più stretti. In questo caso resta possibile confondere una struttura con la persona.
- Giallo per i ritorni rimanenti. Due gruppi plausibili nello stesso riquadro restano senza assegnazione. Le soglie sono sperimentali e la stima non copre le persone distese.

Con le impostazioni iniziali, su 3.017 campioni originali delle 16:45, 369 contengono riquadri YOLO. In 225 campioni si trova un'associazione con corsia stimata, in 71 un'associazione senza verifica dei filari, in 57 ci sono punti proiettati ma nessuna associazione e in 16 mancano punti proiettati. In 43 dei 369 campioni almeno un punto viola cade in un riquadro. Sono conteggi di copertura, senza annotazioni di verità a terra.

Esegui `node associazione.test.js` per i casi sintetici oppure `node associazione.test.js --anello` per includere i dati locali. Con «Persona DX» al frame 443 si distinguono sei punti rossi dai ritorni viola nello stesso riquadro.

### 7.6.4 · Misure per riquadro YOLO

Apri [Analisi guida](WEB/Analisi_guida.html#proiezione) con YOLO, Punti LiDAR, Associa YOLO e Misure attivi. Per ogni gruppo rosso si mostrano la mediana delle distanze radiali e la mediana delle componenti laterali di ciascun raggio (distanza per seno dell'angolo). Il riferimento è il centro del LiDAR sull'asse del Rover. Il segno positivo indica destra. «Davanti» copre ±15 cm per convenzione visiva. La distanza riguarda le superfici osservate. La posizione non indica la traiettoria o l'ingombro del Rover.

La percentuale è la confidenza YOLO. L'affidabilità della misura è una valutazione sperimentale senza calibrazione statistica. La dispersione indica massimo meno minimo delle distanze radiali.

- **Bassa** se la corsia manca, il riquadro supera 120 ms, ci sono meno di 4 punti o la dispersione supera 25 cm.
- **Buona** con corsia di qualità buona, riquadro entro 80 ms, almeno 5 punti e dispersione entro 15 cm.
- **Media** nei casi restanti con associazione valida. Oltre 200 ms dal campione YOLO o senza gruppo valido la misura scompare.

Sui 3.017 campioni YOLO delle 16:45, con proiezione iniziale e al tempo di ciascun campione, risultano 297 stime in 296 campioni. Di queste 138 sono buone, 79 medie e 80 basse. Al frame 4223 il secondo riquadro appare su una struttura a destra con misura di 2,61 m e affidabilità bassa. Considerarlo un possibile falso positivo. Restano da verificare distanze e scarti con riferimenti fisici.

### 7.6.5 · ID, ricordo e corridoio nella vista LiDAR

Apri [Persone e corridoio](WEB/Analisi_guida.html#corridoio). Il video e la vista 2D condividono gli ID. La spunta «Persone e ID» controlla i rombi sul LiDAR. Tieni attivi YOLO, Punti LiDAR e Associa YOLO. I pallini rossi senza etichetta restano candidati ostacoli generici.

- **Rombi** colorati secondo le soglie della fase 7.7.1. Il punto esclamativo segnala l'intersezione anche per i ricordi.
- **Rombo arancione tratteggiato** per l'ultima posizione associata, con età. Il menu consente di disattivare il ricordo o mantenerlo per 0,5 o 1 s. La trasformazione usa i FIX registrati, interpolati se separati al massimo da 1,5 s, l'ultima prua IMU entro 500 ms e i 43 cm fra antenna e LiDAR. Senza posa recente vengono sospesi ricordo e corridoio. La persona potrebbe essersi spostata.
- **Fascia blu** sui successivi 6 m della traccia originale, dalla progressiva registrata entro 400 ms. La linea segue anche curve e chiusura dell'anello. Larghezza iniziale ipotetica di 1 m, regolabile da 80 cm a 1,5 m. Si considera la distanza del singolo punto dalla linea, con estremità arrotondate. Il modello non simula l'ingombro del telaio in curva, la frenata o le dimensioni della persona. La fascia non definisce una distanza sicura.

Gli ID derivano dai riquadri YOLO in ordine temporale con IoU almeno 0,30, corrispondenza uno a uno e scadenza dopo 1 s senza riquadro. Restano ripetibili saltando nel video. Dopo un'interruzione prolungata può comparire un nuovo ID per la stessa persona. Resta aperto il caso in scarsa luce al frame 4223.

Con le impostazioni iniziali verifica il frame 443 (ID 1 fuori fascia), 746 (ID 2 dentro), 810 (ricordo di 0,20 s), 830 (ricordo scaduto) e 4114 (svolta). Esegui `node persone_2d.test.js` per geometria e memoria. Nessuna modifica alla guida.

### 7.7.1 · Avvisi simulati alle 16:45

Apri [Persone e avvisi](WEB/Analisi_guida.html#avvisi). Nel pannello sotto le viste usa «Rosso con ID», «Prossimo rosso» o i tempi nella tabella. La barra mostra lo stato su tutti i 9.933 fotogrammi, con priorità al rosso. Il calcolo usa i sensori anche se nascosti. Cambiare larghezza, memoria o proiezione ricalcola gli intervalli.

- Verde quando non emergono interferenze. Non garantisce il passaggio libero.
- Arancione per persona o ricordo entro 6 m anche fuori fascia, ritorno in fascia entro 6 m, riquadro senza misura, YOLO non recente, assenza di ritorni anteriori o corridoio indisponibile.
- Rosso per posizione attuale associata o gruppo di almeno due punti in fascia entro 3 m dal LiDAR. Un punto isolato senza associazione resta arancione. I gruppi uniscono vicini entro 30 cm e usano il ritorno più vicino. Entro 40 cm da una posizione associata in fascia si segnala la vicinanza all'ID. Il ricordo da solo non genera rosso. La fascia esclude il semipiano posteriore.

Con fascia da 1 m e memoria di 1 s si osservano 494,52 s verdi, 81,64 s arancioni e 27,04 s rossi. Un episodio rosso continua anche se la sorgente cambia. Si interrompe se il colore cambia o la lacuna supera 300 ms. Dei 57 episodi, 54 hanno solo LiDAR e 50 durano meno di 0,30 s. La prima segnalazione rossa a 00:11,28 dura 0,16 s. Non è accertato quanti episodi corrispondano a ostacoli reali.

| ID | Arancione | Primo rosso | Preavviso | Minimo associato | Dal rosso al minimo ID |
|---|---|---|---:|---:|---:|
| 2 | 00:38,92 | 00:46,80 | 7,88 s | 1,68 m | 4,48 s |
| 9 | 02:44,40 | 02:55,44 | 11,04 s | 1,13 m | 4,84 s |
| 10 | 04:09,64 | 04:21,40 | 11,76 s | 2,25 m | 1,76 s |

Il preavviso parte dalla presenza continua entro 6 m dello stesso ID, inclusa la memoria. Il minimo ID considera soltanto le misure correnti di quell'ID durante il rosso. Il minimo dell'avviso può appartenere ad altri ritorni. Il calcolo usa tempi video e posa ricostruita offline. Non quantifica il tempo fino all'impatto, la latenza dal vivo o il margine di frenata. Nessun comando al Rover. Verifica le soglie con `node avvisi.test.js`.

### 7.7.2 · Persistenza degli avvisi rossi

Apri [Confronta la persistenza](WEB/Analisi_guida.html#persistenza). La soglia preselezionata di 0,20 s riguarda solo la tabella offline. Il rosso immediato rimane visibile nel lettore. A parità di episodio della 7.7.1, la conferma arriva sul primo campione ancora rosso con tempo trascorso almeno pari alla soglia. Il cambio di sorgente non interrompe la continuità del colore. Un PTS duplicato non aggiunge tempo. La media e il massimo considerano solo gli episodi confermati.

| Soglia | Confermati | Esclusi | Esclusi sotto 1 m | Ritardo medio | Massimo | ID 2 / 9 / 10 |
|---|---:|---:|---:|---:|---:|---|
| Immediata | 57 | 0 | 0 | 0 ms | 0 ms | 0 / 0 / 0 ms |
| 0,10 s | 23 | 34 | 6 | 129 ms | 160 ms | 120 / 120 / 120 ms |
| 0,20 s | 12 | 45 | 8 | 207 ms | 240 ms | 200 / 200 / 240 ms |
| 0,30 s | 7 | 50 | 8 | 343 ms | 360 ms | 360 / 320 / 360 ms |
| 0,50 s | 4 | 53 | 9 | 540 ms | 560 ms | 560 / 560 / 520 ms |

Risultati delle 16:45 con fascia di 1 m, memoria di 1 s e proiezione iniziale. Tutte le soglie conservano i tre episodi con ID. I 45 esclusi a 0,20 s provengono dal solo LiDAR. Quattro contengono ritorni sotto 50 cm. Verificare gli esclusi sotto 1 m prima di interpretare la riduzione come un vantaggio. La registrazione non contiene etichette certe degli ostacoli.

Le valutazioni manuali valgono per tutte le soglie nello stesso confronto. Tornano a «Incerto» al ricalcolo dei dati o alla chiusura. I ritardi misurano il filtro aggiunto, senza latenza dei sensori o frenata. Nessuna soglia applicata al Rover. Verifica con `node avvisi.test.js`.

### 7.7.3 · Verifica degli otto avvisi sotto il metro

Apri [Otto avvisi esclusi](WEB/Analisi_guida.html#vicini) e seleziona un tempo. Il pulsante indica l'inizio dell'episodio e apre il minimo. Le note sono riferite alle impostazioni iniziali della 7.7.2. Per ripetere l'estrazione dai pacchetti compressi esegui `.\.venv\Scripts\python.exe -B verifica_avvisi_vicini.py`. Il file `risultati/guida_164512/avvisi_vicini.csv` riporta i raggi anteriori fra 80 mm esclusi e 2 m, da 2 s prima a 1 s dopo ogni minimo. Le finestre possono sovrapporsi. Il flag compatibile_minimo controlla la distanza e i 150 ms precedenti. Il confronto visivo usa anche i fotogrammi precedenti e successivi della camera USB 1.

| Inizio | Frame minimo | Minimo | Riscontro |
|---|---:|---:|---|
| 04:29,24 | 4437 | 256 mm | Incerto. Prima gruppo centrale a 1,88 m, poi due ritorni laterali di qualità 0 e 4 |
| 04:33,96 | 4512 | 256 mm | Probabile anomalia. Passo iniziale 11,09°, 11 multipli di 256 mm con qualità zero |
| 06:16,48 | 6199 | 661,25 mm | Probabile presenza fisica laterale, tre raggi tra 44,6° e 46,4° |
| 06:16,92 | 6207 | 618,25 mm | Probabile seconda osservazione della stessa presenza, fra 48,8° e 52,3° |
| 07:13,52 | 7139 | 512 mm | Probabile anomalia. Passo iniziale 8,65°, 13 multipli di 256 mm con qualità zero |
| 07:51,32 | 7761 | 861,5 mm | Ramo confermato dall'operatore |
| 07:53,48 | 7797 | 352,5 mm | Incerto. Tre ritorni centrali nella stessa sequenza |
| 07:53,68 | 7800 | 450,5 mm | Incerto. Due ritorni a destra, senza conferma visiva |

Il passo fra i primi due raggi ha mediana 0,897° su 95.566 pacchetti con almeno due raggi. Solo 36 superano 3°. La combinazione con distanze quantizzate e qualità nulla suggerisce anomalie senza stabilirne la causa. Nessun pacchetto è stato scartato.

I minimi delle 06:16 sono distanti circa 4 cm dopo la trasformazione RTK e IMU con compensazione di 43 cm. Entrambi sono oltre il semicampo ottico stimato di 32°. La coincidenza è indicativa e dipende dalla posa. Intorno alle 07:51 i raggi centrali passano da 1,48 m a 0,86 m in circa 1,2 s. Il rosso successivo delle 07:51,80 dura 1,60 s e supera il filtro. Gli episodi brevi possono frammentare uno stesso passaggio. Il ramo è confermato dall'operatore. Nessuna modifica ai controlli del Rover.

### 7.7.4 · Validità dei pacchetti LiDAR

Apri [Validità dei pacchetti](WEB/Analisi_guida.html#validita). Il pannello confronta due simulazioni con gli avvisi originali senza modificarli. Dopo aver generato dati.js, esegui dalla cartella Visione

```powershell
.\.venv\Scripts\python.exe -B validita_lidar.py
.\.venv\Scripts\python.exe -B -m unittest test_validita_lidar
node avvisi.test.js
```

Il generatore verifica l'identità delle scansioni ricostruite sui 9.933 fotogrammi. Salva gli indici dei raggi sospetti in `risultati/guida_164512/validita.js` e la diagnostica in `pacchetti_sospetti.csv`. Il registro contiene misure già decodificate. Mancano i byte per verificare l'integrità della trasmissione. Su 102.344 pacchetti, 6.778 hanno un solo raggio e non consentono il confronto del passo iniziale.

La regola prudente richiede insieme passo iniziale fuori da 0,45–1,50° e almeno tre distanze positive multiple di 256 mm a qualità zero. Quella estesa considera sospetto anche il solo passo oltre 3° oppure la sola sequenza di almeno tre multipli a qualità zero. Sono ipotesi ricavate dal giro in esame. Le due simulazioni mantengono i raggi sospetti se manca la posa o se un pacchetto ordinario fra 60 e 350 ms prima ha un riscontro entro 18 cm in coordinate locali. Si usano FIX interpolati offline, prua IMU e disassamento di 43 cm. Una direzione esclusa resta vuota e il fotogramma modificato resta almeno arancione. Si ricalcolano associazioni, memoria e avvisi.

| Prova con fascia 1 m e memoria 1 s | Sospetti | Frame modificati | Episodi rossi | Con ID | Dopo 200 ms |
|---|---:|---:|---:|---:|---:|
| Originale | — | 0 | 57 | 3 | 12 |
| Prudente | 7 | 13 | 55 | 3 | 12 |
| Estesa | 44 | 74 | 54 | 3 | 12 |

Entrambe rimuovono dal rosso le due probabili anomalie delle 04:33,96 e 07:13,52. Solo la regola estesa esclude anche le 04:43,84 a 2,57 m, con passo di 4,29° e nessun multiplo sospetto a qualità zero. L'episodio resta incerto. Il ramo del frame 7761 resta rosso prima della persistenza. I 12 avvisi confermati a 200 ms hanno gli stessi fotogrammi di conferma in tutte le prove. Nessuna validazione su altre giornate o modifica al Rover.

### 7.7.5 · Revisione dei 12 avvisi confermati

[Rivedi gli episodi](WEB/Analisi_guida.html#rossi) sul giro del 17 dicembre alle 16:45. I pulsanti indicano il tempo video e la distanza alla conferma con fascia 1 m, memoria 1 s e persistenza 200 ms. La classificazione è manuale e resta fissa. Il tempo video parte dal primo PTS (320 ms).

| Episodi | Interpretazione |
|---|---|
| 1–3 | Persone visibili, ID 2, 9 e 10. Gli ID non contano persone distinte. |
| 4 | Persona probabile in uscita a sinistra, visibile senza ID associato al rosso. |
| 5–7 | Possibili anomalie. Cambia la posizione del gruppo e un solo pacchetto contiene il punto o un suo vicino. |
| 8–10 | Indeterminati. Riscontri locali intermittenti, video scuro. |
| 11–12 | Ramo confermato dall’operatore nel passaggio e probabile prosecuzione. |

Per ripetere il controllo sui nove casi senza ID esegui `.\.venv\Scripts\python.exe -B riscontri_rossi.py` con dati.js, vigneto.geojson e registrazione originali disponibili. [CSV diagnostico](risultati/guida_164512/riscontri_rossi.csv). Per ogni raggio di riferimento annotato alla conferma, il programma cerca pacchetti decodificati con almeno un ritorno entro 20 cm e ±2 s in coordinate RTK/IMU, includendo il pacchetto di origine. I pacchetti possono appartenere alla stessa scansione. La verifica usa anche dati futuri ed è solo offline.

I nove punti distano 0,93–1,33 m dalla linea del filare più vicino nella mappa permanente. Nessun elemento strutturale identificato con certezza. Restano possibili sporgenze o tiranti. Un riscontro isolato non dimostra un falso allarme. La persistenza attuale misura la continuità del rosso e può accumulare gruppi distinti. Nessun cambio ai filtri o alla guida.

### 7.7.6 · Persistenza spaziale offline

[Confronto interattivo](WEB/Analisi_guida.html#spaziale) e [CSV dei 57 episodi](risultati/guida_164512/persistenza_spaziale.csv). Per rigenerare i tempi dei raggi esegui `.\.venv\Scripts\python.exe -B validita_lidar.py` e riapri la pagina. Test con `node spaziale.test.js`. La tabella segue i controlli del replay. Il CSV riporta la prova con fascia 1 m e memoria 1 s del 17 dicembre alle 16:45.

Il confronto usa gli avvisi originali senza maschere sui pacchetti. Dei 57 episodi, 12 raggiungono 200 ms di rosso continuo. Sette hanno anche almeno tre tempi di pacchetto distinti distribuiti su almeno 200 ms. Sei mantengono un bersaglio coerente. I casi 5, 6, 7, 8 e 10 della revisione precedente non superano il controllo sui tempi. Il caso 9 non supera la verifica di continuità.

Per un gruppo si usa il raggio più vicino che lo rappresenta. Per una persona si cerca il raggio più vicino alla misura aggregata entro 18 cm. Ogni ritorno è trasformato in coordinate locali al tempo del pacchetto con RTK interpolato, prua IMU e anticipo LiDAR di 43 cm. Fra fotogrammi consecutivi si abbinano prima le coppie più vicine, senza riutilizzare bersagli o collegare ID diversi. Lo stesso tempo di pacchetto non aggiunge una misura né sposta il riferimento. Si richiedono 200 ms sia sui fotogrammi sia sui tempi dei raggi.

Parametri sperimentali scelti su questo giro: tolleranza 18 cm più 1,8 m/s per il tempo trascorso, intervallo massimo 220 ms per coprire un salto di scansione. Il primo tentativo a 180 ms con corrispondenza esatta nello stesso pacchetto ritardava due conferme di 360 ms. Con i parametri finali i ritardi aggiuntivi dei casi 1–4, 11 e 12 sono rispettivamente 0, 160, 40, 0, 80 e 120 ms. I tempi distinti non garantiscono scansioni indipendenti e oggetti vicini possono essere confusi. Serve una registrazione indipendente per validare i parametri. Nessun comando al Rover.

### 7.7.7 · Verifica indipendente

[Altre prove e fotogrammi](WEB/Analisi_guida.html#prove). Dalla cartella Visione esegui `.\.venv\Scripts\python.exe -B verifica_prove.py` e poi `.\.venv\Scripts\python.exe -B analisi_777.py` con Node disponibile. Il primo comando conserva in risultati/verifica_777 i campioni YOLO11n a 5 Hz, imgsz 320 e confidenza 50% senza Pose. Rigenera la cache dei video interessati se cambi modello o parametri. Il secondo esegue il codice del lettore con verifica_777.js ed esporta tre CSV. Gli istanti degli episodi sono in ms dal primo PTS, distance è il minimo in metri, extra indica il ritardo aggiuntivo in ms. Le celle vuote indicano una conferma o un ID assenti.

Su 15 video escluso quello delle 16:45, due hanno telemetria completa. Alle 16:41:09 nessun rosso, alle 16:41:35 si passa da 14 a 6 dopo 200 ms e a 4 con almeno tre tempi distinti su 200 ms. Tutti e quattro superano anche il confronto spaziale. I ritardi aggiuntivi sono 0, 80, 0 e 120 ms. È visibile una persona vicino a ciascuna conferma, solo una ha un ID. Il caso escluso a 13,60 s arriva a 25,6 cm e resta incerto.

Le 13 prove ridotte usano una fascia dritta di 1 m per 6 m, FIX e prua sparsi interpolati offline. Se manca heading_deg si stima la prua con 4,1° meno yaw secondo la calibrazione documentata. I parametri della 7.7.6 restano invariati. In totale 120 rossi, 20 dopo 200 ms, 8 con tempi sufficienti, gli stessi 8 con continuità spaziale. Alcuni video hanno lunghi vuoti LiDAR. Nessun rosso non dimostra l’assenza di ostacoli. I risultati non misurano il tasso di falsi positivi.

In Disteso_Lontano, finestra visiva 14,00–26,60 s, 2.120 pacchetti e 9 campioni YOLO positivi su 64. I nove riquadri sono più larghi che alti, esclusi da associazione.js e privi di ritorni proiettati all’interno con la geometria attuale. Le quattro associazioni dell’intero video avvengono dopo 28 s durante il rialzo. Nessun rosso iniziale. Il caso richiede una verifica separata della visione senza distanza LiDAR.

### 7.7.8 · Avviso video indipendente dal LiDAR

[Confronto sincronizzato](WEB/Disteso.html) e [CSV per campione](risultati/disteso_778/confronto.csv). Dalla cartella Visione esegui `.\.venv\Scripts\python.exe -B disteso_778.py` con Node disponibile. Per ricalcolare solo gli avvisi usa `node disteso_778.js`. Test con `node disteso_778.test.js`.

YOLO11n senza Pose, classe persona al 50%, 203 campioni per risoluzione a 5 Hz sugli stessi PTS di Disteso_Lontano. L’inferenza usa l’immagine intera con ridimensionamento proporzionale e margini per il passo della rete. I riquadri orizzontali sono ammessi. L’avviso arancione richiede lo stesso ID (IoU almeno 0,30) su campioni consecutivi per almeno 200 ms. Campione senza rilevamento, PTS ripetuto o intervallo oltre 300 ms interrompono la conferma. Nessuna memoria dopo la perdita. Gli ID sono locali a ciascuna risoluzione.

| Dimensioni | Rilevamenti su 64 | Campioni con avviso | Primo avviso nel tratto |
|---|---:|---:|---:|
| 320 × 256 | 9 | 4 | 25,60 s |
| 416 × 320 | 21 | 13 | 21,40 s |
| 640 × 480 | 26 | 21 | Già attivo a 14,00 s |

Il tratto disteso 14,00–26,60 s è annotato manualmente. Si elabora l'intera sequenza senza azzerare la storia a 14 s. A 640 passano 6,80 s fra l’ultimo avviso a 17,20 s e il successivo a 24,00 s. I rilevamenti a 20 e 22 s sono isolati. La prova misura la presenza di avvisi nei campioni di un singolo video. Nessuna classificazione della postura, stima metrica, modifica ai rossi LiDAR o comando di guida.

### 7.7.9 · Memoria dell’avviso video

[Selettore di memoria](WEB/Disteso.html) e [CSV delle 60 combinazioni](risultati/disteso_778/memoria.csv). Il selettore parte da 0 s. L’arancione indica una conferma attuale e il viola una precedente ancora in memoria. Nessuna posizione stimata durante la perdita. Si conserva l’avviso dalla conferma più recente di una persona, inclusa la scadenza. I rilevamenti isolati non prolungano il tempo. Si misura la continuità dell’avviso complessivo, senza attribuire la stessa identità dopo una perdita.

| Durata | 320 × 256 | 416 × 320 | 640 × 480 | Residuo dopo uscita a 640 |
|---|---:|---:|---:|---:|
| 0 s | 4 | 13 | 21 | 0 s |
| 1 s | 6 | 27 | 31 | 0–0,60 s |
| 3 s | 6 | 27 | 46 | 1,84–2,60 s |
| 5 s | 15 | 35 | 56 | 3,84–4,60 s |
| 8 s | 30 | 50 | 64 | 6,84–7,60 s |

Conteggi su 64 campioni fra 14,00 e 26,60 s, inclusa la memoria accumulata prima del tratto. A 640 con 8 s si contano 21 conferme e 43 ricordi. A 5 s rimangono scoperti 8 campioni da 22,40 a 23,80 s. Le uscite sono annotate al primo campione a 5 Hz senza persona visibile dopo il passaggio, a 30,20 s (Disteso), 14,60 s (Attraversamento), 37,40 s (Diagonale), 36,84 s (Accovacciato). Il residuo è il tempo positivo fra uscita e scadenza teorica dell’ultima conferma. Nessuna nuova conferma negli 8 s successivi. La precisione delle annotazioni è limitata dal campionamento. Una persona fuori campo potrebbe essere ancora vicina al Rover.

Dopo le fasi 7.7.7 e 7.7.8 esegui `.\.venv\Scripts\python.exe -B uscite_779.py`, poi `node memoria_779.js` e `node memoria_779.test.js`. I tre video aggiuntivi usano la cache 320 della 7.7.7 e nuove inferenze a 416 e 640. Solo simulazione offline.

### 7.4.4 · Scenari problematici

Le simulazioni a 40 e 60 cm restano per confronto storico. La 7.4.5 è in pausa. Per le nuove simulazioni considera al massimo ±20 cm di scostamento iniziale. Questa scelta riguarda gli scenari, senza modifiche ai limiti del simulatore o alla guida. La [mappatura satellitare](../docs/gap-visione-lidar-fusione.md#mappatura-satellitare-dopo-la-fase-77) seguirà le fasi 7.5–7.7.

In [Analisi guida](WEB/Analisi_guida.html) apri «7.4.4 · Tracce decentrate e anomalie simulate». Il selettore alterna filari ideali, misure modificate e anomalie. La tabella è indipendente dal cursore video. Le prove usano la configurazione 7.4.3 del 17 dicembre. Per rigenerarle da Visione

```powershell
.\.venv\Scripts\python.exe -B scenari_centraggio.py
.\.venv\Scripts\python.exe -B -m unittest test_scenari_centraggio
```

Il riepilogo è in risultati/guida_164512/scenari.json, i singoli campioni in scenari_campioni.json e la vista offline usa scenari.js. Vedi [metodo e limiti](../docs/prove-anello-2026-12-17.md#744--scenari-problematici).

### 7.4.3 · Ottimizzazione offline del ricentraggio

Lo script simula_centraggio.py esegue anche le 27 combinazioni. In [Analisi guida](WEB/Analisi_guida.html) la simulazione si apre disattivata con il modello «7.4.3 · Ottimizzato» preselezionato. Premi «Massima differenza 7.4.2 ↔ 7.4.3» e alterna i modelli sullo stesso fotogramma. Il pulsante di peggioramento confronta sempre il modello selezionato con il dato registrato.

Il file risultati/guida_164512/ottimizzazione.json conserva la selezione, i parametri nell'ordine zona morta (cm), smorzamento (s), transizione (m), e le metriche dei tre segmenti per ogni combinazione. Il file centraggio.json comprende anche il modello optimized e il confronto sul quarto segmento.

### 7.4.2 · Confronto del ricentraggio adattivo

In [Analisi guida](WEB/Analisi_guida.html) attiva «Ricentraggio simulato» e alterna «7.4.1 · Base» e «7.4.2 · Adattivo» sullo stesso fotogramma. Il pulsante di ricerca usa il modello selezionato. «Analisi del giro» confronta i risultati. La simulazione è disattivata all'apertura. La selezione riguarda solo la vista offline.

I comandi della fase 7.4.1 rigenerano entrambe le versioni. Il riepilogo JSON contiene base e adaptive per ogni segmento. I parametri delle testate sono specifici di AnelloFilari1.

### 7.4.1 · Ricentraggio dinamico offline

Apri [Analisi guida](WEB/Analisi_guida.html) e attiva «Ricentraggio simulato». La linea arancione indica lo scarto stimato alla scansione. Il testo mostra il confronto relativo all'ultimo campione guida disponibile e lo spostamento virtuale dell'antenna. «Prossimo peggioramento» porta al primo fotogramma disponibile dopo un campione peggiorato di oltre 1 cm. Le misure originali rimangono invariate.

Da Visione, dopo aver preparato il video, esegui

```powershell
.\.venv\Scripts\python.exe -B simula_centraggio.py
.\.venv\Scripts\python.exe -B -m unittest test_simula_centraggio
```

Il generatore legge i due export guida a PWM variabile del 17 dicembre. Salva il riepilogo dei sei segmenti in risultati/guida_164512/centraggio.json e i campioni della prova video delle 16:45 in centraggio.js. Nessun comando al Rover. Vedi [metodo e limiti](../docs/prove-anello-2026-12-17.md#741--ricentraggio-dinamico-offline).

### 7.3.17 · Grafici delle prestazioni

Apri [Confronto PWM](WEB/Prestazioni_PWM.html) oppure selezionalo dal pannello WEB. Scegli il tratto e l'asse orizzontale. Ogni punto riassume fino a 2 metri e mostra i dettagli al passaggio del mouse, al tocco o con il tasto Tab. Le letture LiDAR mancanti sono escluse da entrambe le prove dello stesso tratto.

Per rigenerare i dati esegui da Visione `.\.venv\Scripts\python.exe -B confronto_pwm.py` con i registri del 17 dicembre e la mappa preparata. Il file confronto_pwm.js accanto a confronto_pwm.json consente l'apertura offline. La vista non modifica lo slider di Riproduzione.

### 7.3.16.7 · Mappa permanente del 17 dicembre

Apri la [Mappa permanente](WEB/Mappa_permanente.html). La spunta «Mappa permanente» alterna la fusione e la prova delle 16:45. Per verificare i casi nuovi seleziona «Solo i 13 pali inizialmente previsti». Viola con bordo giallo indica riscontri ripetuti, giallo indica posizioni ancora da verificare. Passa sui simboli per leggere il numero di passaggi.

Dopo mappa_filari.py e pali_guida.py esegui da Visione

```powershell
.\.venv\Scripts\python.exe -B unisci_filari.py
.\.venv\Scripts\python.exe -B -m unittest test_unisci_filari
```

Il generatore rilegge le cartelle Anello_2026-12-17_* e sostituisce solo i prodotti derivati in risultati/guida_164512. Conserva vigneto.js per la vista, vigneto.geojson per le geometrie WGS84 e rilievi.json per le osservazioni dei singoli registri. La fusione è limitata all'area dei quattro filari già mappati.

### 7.3.16.6.2 · Pali irregolari osservati in inversione

Lo script pali_guida.py rigenera anche il livello «Pali in testata» nella [Mappa dei filari](WEB/Mappa_permanente.html#singola). Seleziona un'inversione e passa il puntatore sui rombi per leggere filare, numero di ritorni, arco di osservazione e dispersione. Il nucleo viola indica un candidato terminale, quello scuro un gruppo interno alla zona di testata. Il file pali.geojson contiene queste ipotesi sotto il tipo irregolari. Prove sintetiche con `.\.venv\Scripts\python.exe -B -m unittest test_pali_testate`.

### 7.3.16.6.1 · Griglia dei pali

Lo stesso comando `pali_guida.py` genera anche la griglia. In [Mappa dei filari](WEB/Mappa_permanente.html#singola) le spunte «Pali previsti» e «Pali confermati dal LiDAR» mostrano rispettivamente i quadrati gialli senza riscontro e quelli viola con bordo giallo. Entrambi rappresentano la posizione stimata dalla griglia. Attiva «Candidati originali» per confrontarla con i ritorni selezionati prima della stima. Il GeoJSON include i due gruppi, la colonna e lo scarto in metri quando disponibile.

Il margine di 7 m per lato è il parametro margin in griglia_pali.py. Dopo una modifica rigenera i dati. Esegui `.\.venv\Scripts\python.exe -B -m unittest test_griglia_pali test_pali_guida` per verificare la geometria.

### 7.3.16.6 · Pali candidati e testate

Dopo aver generato la mappa, esegui da Visione

```powershell
.\.venv\Scripts\python.exe -B pali_guida.py
.\.venv\Scripts\python.exe -B -m unittest test_pali_guida
```

In [Mappa dei filari](WEB/Mappa_permanente.html#singola) attiva «Candidati originali» e «Testate LiDAR». I quadrati rosa indicano ipotesi di pali interni. Gli anelli azzurri mostrano le estremità stimate su tutta la prova. Confrontali con i punti arancioni della simulazione sequenziale. I risultati locali sono in `risultati/guida_164512/pali.js` e `pali.geojson`. Rigenerali dopo ogni nuova elaborazione della mappa. La classificazione è sperimentale e non interviene sulla guida.

### 7.3.16.4 · Traccia ricentrata e pagine dimostrative

Apri [WEB/index.html](WEB/index.html) per mostrare le prove. Tutte le pagine HTML sono in WEB. Mappa_permanente.html apre la vista unita. Togli la spunta «Mappa permanente» per la singola prova. Per trasferire la demo conserva la struttura di Visione con script, stili e risultati.

Dopo aver generato la mappa, esegui da Visione

```powershell
.\.venv\Scripts\python.exe -B ricentra_guida.py
.\.venv\Scripts\python.exe -B -m unittest test_ricentra_guida test_mappa_filari test_estremita_guida
```

Rigenera le tracce ad ogni modifica della mappa. Dal pannello apri [Mappa dei filari](WEB/Mappa_permanente.html#singola) e seleziona «Originale» e «Ricentrata» oppure premi «Correzione massima» per ingrandire il dettaglio. La linea rosa mostra il riferimento originale, quella gialla tratteggiata la simulazione. «GeoJSON tracce» esporta le due geometrie da risultati/guida_164512/tracce.geojson. Uso esclusivamente offline.

### 7.3.16.3 · Mappa permanente dei filari

Apri [Mappa filari](WEB/Mappa_permanente.html#singola) dal disco oppure dal riquadro RTK di Analisi guida. Per rigenerare la mappa dai file originali del giro delle 16:45 esegui da Visione

```powershell
.\.venv\Scripts\python.exe -B -m unittest test_mappa_filari test_estremita_guida
.\.venv\Scripts\python.exe -B mappa_filari.py
```

Il generatore ricalcola le estremità con la variante offline e salva in `risultati/guida_164512/` due file locali. `filari.js` contiene la vista completa con densità LiDAR su celle di 10 cm. `filari.geojson` contiene i quattro livelli vettoriali in WGS84, longitudine e latitudine. Conserva questi file insieme alla prova. Non vengono caricati sul Rover.

La vista iniziale segue i filari. Usa «Nord in alto» per orientare la mappa, la rotella per ingrandire e il trascinamento per spostarti. Il centro intermedio è una stima indiretta. Le linee interrotte restano separate anche nel GeoJSON.

### 7.3.16.2 · Simulazione delle estremità

Da Visione, con la registrazione delle 16:45 disponibile, esegui nella stessa virtualenv di Analisi guida

```powershell
.\.venv\Scripts\python.exe -B test_estremita_guida.py
.\.venv\Scripts\python.exe -B estremita_guida.py
```

Il primo comando esegue tre prove sintetiche. Il secondo genera `risultati/guida_164512/estremita.js` dai raggi originali e confronta le coppie negli intervalli di svolta del CSV. Riapri Analisi guida, seleziona 10 m o 15 m e lascia attiva «Estremità». «Simula 7.3.16.2» è attiva se origine e tempi coincidono con la prova caricata. Togli la spunta per tornare ai punti registrati. I filari viola, lo stato di svolta e gli scostamenti restano quelli originali.

### Prossime verifiche della visione

1. **Taratura sui pali del vigneto.** A Rover fermo, usa un palo isolato che attraversa il piano di scansione a circa 74 cm. Misura con il metro la distanza orizzontale dall'asse del sensore alla superficie del palo. Ripeti a 1, 2, 3 e 5 m, al centro e ai lati. Registra 10 s per posizione, annotando tempo, verso e distanza. Confronta errore e frequenza dei ritorni. Se il metallo dà letture discontinue, ripeti con un pannello opaco più largo. Un palo laterale può indicare la profondità di un bersaglio solo se i due sono allineati trasversalmente e l'assetto è noto.
2. **Confidenza.** Ripetere YOLO11n senza Pose sui medesimi campioni delle tre risoluzioni. Conservare i punteggi grezzi della classe persona prima di soglia e NMS anche quando un'altra classe prevale. Annotare il riquadro del soggetto e confrontare solo candidati sovrapposti, separando gli altri oggetti. Verificare 10, 20, 30, 40 e 50%, conferme consecutive e falsi allarmi nelle scene vuote. Un punteggio sotto il 10% non implica che il modello non abbia prodotto alcun candidato.
3. **Frequenza adattiva.** Confrontare 640×480 a 1 FPS con una prova che aggiunge 320×256 a frequenza maggiore quando compare un candidato. Mantenere verifiche a 640 e tornare subito alla risoluzione alta in caso di perdita. Determinare sperimentalmente se esiste una distanza alla quale il formato ridotto rimane affidabile. Misurare latenza, intervallo massimo senza conferme, falsi positivi e carico reale sul Pi. Nessun comando di guida.
