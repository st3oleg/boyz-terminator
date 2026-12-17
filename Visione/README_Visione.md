# Visione sul computer Windows

Laboratorio offline per le registrazioni del Rover. Non apre le camere e non invia comandi. Eseguire i comandi PowerShell dalla cartella `Visione`.

## Interfaccia di analisi

Aprire [Analisi.html](Analisi.html) in Chrome o Edge con un doppio clic. Funziona offline. Scegliere la sessione dal menu Registrazione. All’apertura la confidenza minima è 50% e la conferma richiede 2 fotogrammi consecutivi. I valori restano invariati passando da un video all’altro.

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

Per la prima analisi apri `registrazioni/Anello_2026-12-17_16-45-12_PWM60/`. Il CSV guida condiviso comprende quattro segmenti. Seleziona il terzo. Per OpenCV mantieni nella stessa cartella il JSON e i file con suffissi `-video.mkv` e `-lidar.jsonl`. Il registro `replay_*.jsonl` contiene la guida. Quello `.sensori.jsonl.gz` conserva GPS, IMU e raggi. La riproduzione grafica congiunta è prevista nella fase 7.3.15.

### Prossime verifiche della visione

1. **Taratura sui pali del vigneto.** A Rover fermo, usa un palo isolato che attraversa il piano di scansione a circa 74 cm. Misura con il metro la distanza orizzontale dall'asse del sensore alla superficie del palo. Ripeti a 1, 2, 3 e 5 m, al centro e ai lati. Registra 10 s per posizione, annotando tempo, verso e distanza. Confronta errore e frequenza dei ritorni. Se il metallo dà letture discontinue, ripeti con un pannello opaco più largo. Un palo laterale può indicare la profondità di un bersaglio solo se i due sono allineati trasversalmente e l'assetto è noto.
2. **Confidenza.** Ripetere YOLO11n senza Pose sui medesimi campioni delle tre risoluzioni. Conservare i punteggi grezzi della classe persona prima di soglia e NMS anche quando un'altra classe prevale. Annotare il riquadro del soggetto e confrontare solo candidati sovrapposti, separando gli altri oggetti. Verificare 10, 20, 30, 40 e 50%, conferme consecutive e falsi allarmi nelle scene vuote. Un punteggio sotto il 10% non implica che il modello non abbia prodotto alcun candidato.
3. **Frequenza adattiva.** Confrontare 640×480 a 1 FPS con una prova che aggiunge 320×256 a frequenza maggiore quando compare un candidato. Mantenere verifiche a 640 e tornare subito alla risoluzione alta in caso di perdita. Determinare sperimentalmente se esiste una distanza alla quale il formato ridotto rimane affidabile. Misurare latenza, intervallo massimo senza conferme, falsi positivi e carico reale sul Pi. Nessun comando di guida.
