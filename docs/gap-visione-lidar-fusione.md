# Analisi dei gap: visione, LiDAR e fusione sensori

Aggiornamento del 17 dicembre 2026. Questa sintesi distingue prove su registrazioni, funzioni disponibili nel software, verifiche sul Rover e sviluppi futuri. Le istruzioni operative sono nella [guida Visione](../Visione/README_Visione.md) e nella [guida del telemetro](telemetro-lidar.md).

## Configurazione riferita

- Rover con Raspberry Pi 4, GPS RTK LC29H-DA e IMU. Il LiDAR 2D COIN-D6 è circa 17 cm sopra il rover, alto 57 cm: il suo piano di scansione è quindi a circa **74 cm dal terreno**.
- Antenna RTK e LiDAR sull'asse longitudinale. L'antenna è 5 cm dietro il centro del telaio. Il LiDAR è 43 cm davanti all'antenna, quindi 38 cm davanti al centro del telaio e meno di 2 cm più alto dell'antenna. La [compensazione geometrica nella memoria](telemetro-lidar.md#geometria-di-montaggio-del-rover) è attiva dalla fase 7.3.12.
- Due videocamere USB Emeet sono circa 3 cm sotto il piano LiDAR, indicativamente a 71 cm da terra: una guarda avanti e una indietro. Campo visivo e inclinazione effettivi sono da misurare.
- Una terza camera CSI OV5647 è su un braccetto regolabile manualmente con viti; la posizione definitiva è ancora da scegliere.
- Gli encoder ruota sono disponibili a magazzino ma non montati. Prima della riparazione era stato riferito slittamento fra cerchione e copertone; dopo la riparazione restano da quantificare lo slittamento sul fondo e la ripetibilità della trazione.
- Per ora non è previsto un apparato di taglio. L'ambito iniziale della visione è diurno, con terreno visibile e persona non nascosta; erba alta, persone parzialmente nascoste e lavoro notturno non sono attualmente coperti.

## Stato e obiettivi

| Fase | Stato al 17 dicembre |
|---|---|
| OpenCV e YOLO11n, fino alla 6.6 | Analisi offline su Windows, filtri, confronto e salvataggio dei profili |
| 7–7.2 | Prove ONNX FP32 sul Pi 4 con video registrati. Rilevamento dal vivo ancora da collaudare |
| 7.3.1–7.3.2 | Telemetro offline e dal vivo con misura frontale e tra due ritorni |
| 7.3.3–7.3.6 | Stima dei due filari, scarto laterale, angolo e confronto con la traccia RTK |
| 7.3.7–7.3.9 | CSV automatico, candidati ostacoli nel telemetro e registro compresso GPS, IMU e raggi LiDAR |
| 7.3.10–7.3.11 | Filari memorizzati ed estremità presenti in registrazioni sul campo. Restano da verificare stabilità e riaggancio |
| 7.3.12 | Compensazione dei 43 cm verificata in simulazione. Resta il confronto geometrico con pali misurati |
| 7.3.13 | Esportazione del CSV guida dall’HP e confronto con i segmenti salvati sul Rover |
| 7.3.14 | Scarti sincronizzati con FIX e IMU. [Prova delle 16:45](prove-anello-2026-12-17.md) con 674 confronti diretti e 1.607 interpolati |
| 7.3.15–7.3.17 | Da sviluppare o completare la riproduzione grafica offline, la verifica per cartella e il confronto sullo stesso tratto |
| 7.4 | Proposta di ricentraggio facoltativo per singola traccia dopo la registrazione |
| Verifica sul campo | Confrontare gli stessi riferimenti prima e dopo la svolta |
| Sviluppi futuri | Mappa persistente e fusione camera–LiDAR in osservazione |

## Videocamere e visione

Lo streaming WebRTC/WHEP e il formato delle registrazioni sono indipendenti. La registrazione conserva i fotogrammi MJPEG in MKV. Per l'analisi conservare originale, JSON della missione e JSONL LiDAR insieme. Usare eventuali copie compresse per la consultazione e controllare i tempi prima di associarle ai sensori. [Video e telemetria](video-telemetria-e-rete.md) · [Registrazione durante Riproduzione](riproduzione-traccia.md)

L'[interfaccia Windows](../Visione/Analisi.html) permette di selezionare la registrazione, esaminare i fotogrammi, scegliere le classi e confrontare configurazioni. Il profilo di riferimento usa confidenza al 50%, due fotogrammi consecutivi, identificativi individuali e memoria temporale configurabile. Le classi animali selezionate sono cane, gatto, uccello e pecora. La simulazione a 1, 2, 5, 10, 15 o 30 FPS dipende dal video sorgente. La memoria di una persona rilevata è distinta dalla memoria geografica dei filari.

YOLO Pose è disattivato di default. Nel menu delle persone è possibile riattivarlo ogni tre campioni con presenza rilevata per studiare posture in piedi, sedute, accovacciate e distese. Qualunque postura resta rilevante. Il rilevatore può perdere una persona anche quando Pose è disattivato. La traiettoria occupata dal Rover resta da visualizzare.

Sul Pi 4 il profilo sperimentale punta a 5 FPS con tre thread, YOLO11n a 320×256 e Pose disattivato. Il fotogramma 640×480 viene ridimensionato e completato con bande, mantenendo il campo visivo. Con una persona il rilevatore ha raggiunto 8,640 FPS medi offline. Con Pose ogni tre immagini la media è stata 6,077 FPS, con 40 immagini su 120 oltre 200 ms. La RAM disponibile non garantisce una frequenza costante. Nelle prossime prove riportare CPU e RAM usate rispetto ai rispettivi totali, temperatura e FPS effettivi con gli altri servizi attivi. [Misure sul Raspberry](../Visione/misure-raspberry.md)

Nella prova riferita sul soggetto disteso il primo rilevamento a 640×480 ha preceduto quello a 320×256 di 12,4 s. È un risultato della singola prova. Restano da confrontare i punteggi grezzi, i falsi positivi e i mancati rilevamenti alle tre risoluzioni, inclusa 416×320. Valutare poi 640×480 a 1 FPS con passaggio a frequenza maggiore a 320×256 quando la distanza lo consente. Verificare anche la perdita del soggetto dopo il cambio.

Restano da misurare campo visivo e inclinazione delle Emeet, posizione della OV5647 e trasformazione camera–LiDAR.

### Persona distesa e limiti di copertura

Il piano LiDAR a 74 cm può passare sopra una persona distesa; anche la vista delle camere può essere ostruita. Un rilevatore generico può non riconoscere sagome distese. Occorrono immagini rappresentative, rilevamento di ostacoli bassi anche senza classificazione, studio delle zone cieche e una funzione di arresto indipendente progettata per il veicolo. Il watchdog software e i riquadri video non dimostrano la protezione. La prova della persona distesa va definita e verificata con manichini, distanze, velocità, latenze e spazio di arresto misurati.

Con erba alta o persona parzialmente nascosta, l'occlusione può impedire il riconoscimento e richiedere sensori o posizionamenti aggiuntivi. Di notte servono illuminazione adeguata o sensori idonei e prove specifiche. Questi scenari non rientrano nell'ambito iniziale e non sono dimostrati dalle prove diurne.

## LiDAR e mappa dei filari

I filari distano indicativamente 3 m e i pali consecutivi circa 4,80 m, con tre piante intermedie e una in corrispondenza del palo. Entrambe le distanze variano. La lettura frontale di 4,78 m riferita dall'operatore è una verifica puntuale. Non calibra automaticamente la distanza di una persona nelle immagini.

Nel [telemetro](telemetro-lidar.md) le linee verdi seguono i ritorni attuali, il tratteggio giallo indica la mezzeria e i pallini rossi i gruppi di ritorni interni, anche posteriori. Una persona che segue il Rover può produrre un gruppo. L'ipotesi di una fascia centrale normalmente sgombra serve a evidenziare anomalie. Un pallino non identifica una persona. Sul segmento con manichino disteso sono stati osservati anche ritorni anteriori nulli.

Durante Riproduzione il Raspberry salva gli scarti anche con telemetro chiuso e video disattivato. Il CSV a 5 Hz obiettivo e il file sensori associato a 20 Hz obiettivo condividono nome e identificativo. La frequenza di lettura non coincide necessariamente con quella di aggiornamento del GPS. Le prove e i limiti sono nella [guida del telemetro](telemetro-lidar.md).

La memoria recente usa RTK e prua IMU per ridisegnare i segmenti in viola e le estremità stimate in arancione. Dura fino a 120 s in RAM. Una mappa persistente richiederà più passaggi e una verifica delle strutture stabili rispetto agli ostacoli temporanei. SLAM e odometria restano ipotesi da valutare.

**Decisione per la prima registrazione rapida.** Al termine proporre per quella singola traccia se mantenerla o ricentrarla automaticamente. La scelta iniziale conserva l'originale. La sostituzione dei punti è futura e richiede una selezione esplicita per ogni registrazione. [Criteri di ricentraggio](telemetro-lidar.md#ricentraggio-facoltativo-dopo-la-registrazione)

Gli encoder aiuterebbero a stimare il movimento fra aggiornamenti, ma lo slittamento sul terreno e fra cerchione e copertone rende la sola rotazione delle ruote una misura incerta dello spostamento. Confrontarla con GPS, IMU e scansioni LiDAR; valutare il fissaggio meccanico degli encoder e del copertone. Una posa errata può deformare o duplicare le pareti nella mappa.

Per associare camera e LiDAR servono calibrazione interna della camera, trasformazione spaziale fra sensori, timestamp coerenti e compensazione del movimento durante la scansione. Proiettare i punti sull'immagine per verificare l'allineamento, quindi trasformarli nella mappa con la posa del rover e la relativa incertezza. La camera vede un'immagine, il LiDAR solo un piano: non ogni oggetto nell'immagine avrà punti LiDAR corrispondenti.

## Fusione e avvisi

Un supervisore a bordo dovrebbe ricevere misure, timestamp, qualità e stato di salute di camera, LiDAR, GPS, IMU e controllore. La pagina dovrebbe mostrare evento, sensore, ora e stato, distinguendo informazioni, degrado e allarmi, con storico consultabile. I dati scaduti o mancanti rappresentano uno stato sconosciuto, non strada libera.

La risposta al pericolo deve avvenire a bordo senza dipendere dalla pagina o dalla rete. Per un pericolo critico non attendere necessariamente la conferma di due sensori: definire quali rilevamenti o guasti impongono arresto, come riarmare e come verificare la funzione. La fusione software non sostituisce una protezione indipendente validata.

## Ordine delle prossime verifiche

1. Verificare la compensazione dei 43 cm sul campo. Confrontare la posizione degli stessi pali prima e dopo una rotazione. Controllare tempi dei FIX, pacchetti persi e carico del Raspberry.
2. Verificare nel vigneto il riconoscimento delle testate e il riaggancio nella corsia successiva. Confrontare più passaggi e usare i dati originali per valutare il ricentraggio facoltativo.
3. Calibrare le camere rispetto al LiDAR. Misurare rilevamento, zone cieche e latenza con manichini e distanze note. Tenere separati i dati di prova dalle funzioni di arresto.
4. Valutare mappa persistente e fusione in osservazione. Restano da validare le risposte ai guasti, la protezione indipendente e le distanze di arresto.
