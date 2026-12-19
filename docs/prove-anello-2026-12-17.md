# AnelloFilari1 · prove del 17 dicembre 2026

La prova delle **16:45:12–16:55:15** è il punto di partenza per l’analisi offline. Contiene video USB 1, traccia originale e percorsa, comandi, scostamenti, GPS RTK, IMU e LiDAR. Il Rover ha registrato un arresto operatore. Il segmento delle 16:55:32–16:55:41 ha solo scostamenti e sensori sul Rover. Il CSV del telemetro prosegue fino alle 16:58:37. Non risulta un video continuo fino alle 16:57.

Le versioni pubblicate per questa prova sono Rover `2420acb` e HP `b61961c`. Le ore nel testo sono italiane (UTC+1). Nei file converti le ore con suffisso `Z` o `+00:00` prima di confrontarle con i nomi locali.

## Dove trovare le prove sul PC

Parti dall’[indice delle prove](../Visione/registrazioni/README_registrazioni.md). Le registrazioni sono escluse da Git e si consultano nel workspace Windows. I 72 file del Raspberry hanno 72 impronte SHA-256 distinte. I sette export del browser si aggiungono a questi file.

| Gruppo | Contenuto | Criterio di analisi |
|---|---|---|
| Mattino | 30 file già presenti, dieci gruppi di JSON, MKV e LiDAR | Le quattro parti di `17-12-26-totale` seguono l’ordine A, B, C, D |
| Pomeriggio | 42 file in 14 cartelle `Anello_2026-12-17_*` | Ogni cartella rappresenta un segmento di Riproduzione |
| Browser | Due export A nella cartella delle 16:01 e cinque in `Export_condivisi_2026-12-17` | Conservare i file interi e filtrare per segmento o intervallo |

Il primo CSV delle 14:45:35 è privo del registro sensori associato. I 13 registri compressi successivi si chiudono con evento `stop` e riportano `lost=0`. Questo contatore riguarda il buffer dopo la decodifica seriale. Alle 15:15 il filmato dura circa due secondi, mentre il registro sensori prosegue fino alle 15:25:37. I quattro nuovi MKV sono stati decodificati con OpenCV fino al conteggio dichiarato.

## Export da associare

- `Filare1.csv` è il telemetro dalle 15:36:50 alle 15:41:42. Interseca tre segmenti.
- A delle 16:01 comprende 667 campioni al 40%. B ripete A e aggiunge 1.157 campioni al 58% dalle 16:04:53. Per il totale usare B una sola volta. Le velocità GPS mediane osservate in rettilineo erano 0,178 e 0,424 m/s, escludendo il rallentamento preventivo. I percorsi differiscono e non isolano l’effetto del PWM.
- `16.45_corsia-*.csv` raccoglie la vista manuale dalle 16:40:30. Il file `Guida_*T15-41-09.273Z_PWMvariabile.csv` contiene invece i quattro segmenti della tabella. Non sommare questi campioni a quelli del registro di bordo.

| Segmento guida | Avvio sul Rover | Slider | Campioni guida |
|---|---|---:|---:|
| 1 | 16:41:09 | 40% | 46 |
| 2 | 16:41:35 | 40% | 1.030 |
| **3** | **16:45:12** | **60%** | **2.940** |
| 4 | 16:55:32 | 60% | 43 |
| Totale | | | 4.059 |

## Prova delle 16:45

Apri `Anello_2026-12-17_16-45-12_PWM60`. L’identificativo multimediale è `ea0b1d564d2b4f1d9c73f71641fcc711`. Il campo `full_recording.sensor_id` collega il segmento ai file `f12985eb0681`.

| File | Controllo eseguito |
|---|---|
| JSON missione | 596 punti di traccia con FIX distinti validi |
| MKV | 9.933 fotogrammi MJPEG 640 × 480 decodificati |
| LiDAR JSONL | 102.344 pacchetti |
| Guida `replay_*.jsonl` | 2.940 campioni, sequenza continua, `dropped=0` |
| Sensori `.sensori.jsonl.gz` | 604 aggiornamenti FIX etichettati validi, 5.992 aggiornamenti IMU validi, 102.344 pacchetti LiDAR |
| CSV scostamenti | 2.981 righe, di cui 2.327 con scarto LiDAR disponibile |

Il registro guida e il CSV hanno cicli di acquisizione separati. Associa `campione_utc` del JSONL alla stessa chiave del CSV. Una riga può essere riutilizzata o mancare. Non allineare per numero di riga. Per il filmato usa i tempi di presentazione del MKV e `capture.video.time_origin`. Per i raggi usa i timestamp del registro compresso. I due file con pacchetti LiDAR possono contenere gli stessi ritorni.

### Copertura del confronto RTK–LiDAR

Conta la colonna `confronto` nel CSV di bordo. Il solo campo `metodo_rtk` può indicare una proiezione diretta anche quando manca la corsia.

| Esito | Righe | Quota sul totale |
|---|---:|---:|
| `OK` | 674 | 22,6% |
| `OK interpolato` | 1.607 | 53,9% |
| Confronto disponibile | 2.281 | 76,5% |
| Confronto assente | 700 | 23,5% |

Tra le 2.327 righe con scarto LiDAR, 2.281 hanno un confronto (98,0%). Questo denominatore include qualsiasi fase con scarto disponibile. La verifica dell’obiettivo del 90% sui soli tratti regolari richiede ancora di selezionare quei tratti. Le percentuali misurano la disponibilità. Per stimare l’accuratezza servono riferimenti indipendenti.

La memoria contiene linee in 2.981 righe, estremità in 534 e stato di svolta in 449. Uno stesso palo può apparire in molte righe. Verificare che resti fermo nella mappa durante la rotazione, tenendo conto dei 43 cm fra antenna e LiDAR. Vedi [geometria e sincronizzazione](telemetro-lidar.md).

## Copia su Windows

1. A riproduzione conclusa attendi il salvataggio. Dalla pagina HP scarica traccia percorsa, CSV guida e registro errori prima di ricaricare. Il comando seguente legge solo il Raspberry.
2. Sul Raspberry controlla `findmnt -T ~/Documents/missions -o TARGET,SOURCE,FSTYPE`. Con overlay temporaneo conserva i file altrove prima di spegnere. Dopo il riavvio controlla anche la versione con `git -C ~/Documents log -1 --oneline`.
3. Sul PC di questa prova usa PowerShell, Python 3.12 e l’alias SSH `Terminator-Tailscale`. Il programma locale richiede la data nel formato anno-mese-giorno.

```powershell
Set-Location "$HOME\Documents\Terminator\boyz-terminator-main\Visione"
python .\scarica_giornata.py 2026-12-17
```

Il programma cerca nel percorso standard `~/Documents/missions` per data nel nome o ultima modifica in Italia. Include i gruppi multimediali associati. Confronta per contenuto i file nelle sottocartelle di `registrazioni` e verifica i nuovi dati prima della rinomina. La destinazione iniziale è `Download_Rover_17-12-26`. Dopo un’interruzione ripeti il comando. Un file `.part` è incompleto.

Il 17 dicembre erano già presenti 1.780,9 MiB. Il trasferimento ha aggiunto 817,7 MiB. Il risparmio deriva dai file saltati. Per una nuova prova verifica anche che i registri si chiudano e che gli allegati elencati nel JSON siano presenti. L’impronta conferma la copia del file, senza garantire che tutti i sensori abbiano funzionato.

## Inversioni

Sui 2.265 confronti validi fuori dallo stato di svolta, lo scarto assoluto mediano è 1,66 cm per l'antenna rispetto alla traccia e 10,97 cm per il LiDAR rispetto alla mezzeria. I rispettivi 95° percentili sono 4,28 e 24,84 cm. La mediana assoluta della differenza è 10,05 cm. Prima dell'avviso breve lo scarto LiDAR mediano con segno vale −9,00 cm. Fra la fine della prima inversione e la seconda vale +7,37 cm. Lateralità e segno seguono la direzione di marcia. Un'unica correzione costante richiede ulteriori verifiche.

| Stato turning | Frame iniziale | Variazione prua | Segmenti viola comuni | Dispersione viola mediana / P95 | Estremità arancioni |
|---|---:|---:|---:|---:|---|
| 16:48:34,353–16:48:34,963 | 3321 | +0,4° | 20 | 10,00 / 15,10 cm | Prima comparsa della coppia |
| 16:48:49,742–16:49:33,820 | 3574 | −150,2° | 20 | 7,84 / 20,24 cm | Due per 219 righe, dispersione 7,12 / 19,05 cm |
| 16:54:11,769–16:54:57,244 | 8876 | −146,1° | 14 | 6,64 / 22,76 cm | Nessuna nelle 226 righe |

Il primo evento è breve e senza inversione della prua. La coppia arancione è già presente 15,4 s prima della prima svolta lunga. Nella seconda manca anche lo stato di avvicinamento confermato. La traccia è stata registrata a occhio e non costituisce un riferimento per il centro reale della corsia.

Il calcolo riproietta le coordinate locali in un piano est/nord con posizione GPS e prua IMU interpolate al tempo del CSV e LiDAR 43 cm avanti. Per ogni segmento rigido presente per tutto l'intervallo usa la lunghezza arrotondata a cinque decimali come identificatore, scartando lunghezze ambigue. Per ciascun estremo misura la distanza dalla sua posizione mediana e aggrega le distanze. La dispersione include differenze temporali fra la posa usata in registrazione e quella ricostruita. Questa verifica interna usa gli stessi sensori della memoria. Per validare la precisione assoluta occorrono pali misurati indipendentemente.

## 7.3.16.1 · Seconda inversione

Tempi relativi al primo fotogramma. Ricostruzione offline sui 102.344 pacchetti del file sensori, con finestre di 150 ms ai tempi del CSV, FIX ricavato da fix_ms, ultima prua IMU valida e LiDAR 43 cm avanti. Si riusano estimate_lane e LaneMemory.update. L'allineamento è approssimato. La svolta ricostruita anticipa il CSV di circa 0,2 s.

- A 08:35.74 un ritorno a 17,32° a destra, distanza 4,489 m e qualità 172, allunga la stima destra da 2,04 a 4,21 m in avanti. Dopo 0,20 s torna a 1,86 m. Il riferimento più avanzato resta in memoria. Il dato non identifica l'oggetto colpito.
- Fra 08:38.68 e 08:44.68 si ricostruiscono 23 stime valide. In 13 casi le due estremità sono entro 1,80 m in avanti e differiscono di al massimo 1,20 m. A destra distano però 2,08–2,50 m dal riferimento memorizzato. Il criterio richiede meno di 0,60 m su entrambi i lati. Nessuna conferma.
- Escludendo solo quel ritorno dalla stima delle 08:35.74, la distanza destra nelle 13 stime scende a 0–0,42 m. Si raggiungono tre conferme a 08:39.98 e quattro a 08:40.19. A 08:40.39 il contatore torna a zero. Non si raggiungono altre tre conferme. Alla svolta delle 08:59 la coppia manca anche nella simulazione. La validità massima di 8 s sarebbe comunque trascorsa.

Prima di intervenire sul Rover, provare offline la conferma su più scansioni dei prolungamenti isolati e verificare separatamente come mantenere una coppia confermata fino al superamento della testata. Controllare anche il breve avviso della prima inversione per evitare falsi positivi.

### Controllo dell'assetto sulla collinetta

Fra circa 01:03 e 01:22 il moto verticale della scena e la rotazione dell'immagine, stimati con flusso ottico e trasformazione affine parziale su intervalli di 300 ms, correlano rispettivamente con le variazioni di roll (+0,97) e pitch (−0,97) del sensore. Le correlazioni incrociate sono +0,12 e −0,18. La vista offline scambia gli assi. Restano da verificare lo zero su piano orizzontale e i versi con inclinazioni note del telaio sui due assi.

## 7.3.16.2 · Persistenza delle estremità in simulazione

La [procedura offline](../Visione/README_Visione.md#73162--simulazione-delle-estremità) usa i raggi completi, compreso il ritorno isolato. Si ricostruisce la posa ai tempi del CSV come nella fase precedente. Lo stato di svolta registrato serve solo per il confronto.

1. Per lato, due scansioni distanti almeno 150 ms e meno di 1,5 s devono concordare entro 60 cm. Si conserva il minore dei due avanzamenti come prolungamento supportato.
2. Dopo tre stime bilaterali coerenti si blocca la coppia in coordinate est/nord. Un prolungamento confermato oltre 60 cm può annullarla. Il limite di 8 s è rimosso. Una discontinuità di posa oltre 3 s o 4 m azzera la simulazione.
3. I punti appaiono quando entrambi sono almeno mezzo metro dietro il LiDAR lungo il filare. La riproiezione usa FIX RTK, prua IMU e anticipo del LiDAR di 43 cm. La coppia resta durante la rotazione e scompare al nuovo aggancio stabile.

| Intervallo CSV | Campioni con coppia originale | Campioni con coppia simulata | Distanza massima dal LiDAR nella simulazione |
|---|---:|---:|---:|
| Prima inversione | 219/219 | 219/219 | 8,46 m |
| Seconda inversione | 0/226 | 226/226 | 9,25 m |

Una sola coppia fissa per inversione. Nel player la seconda compare al fotogramma 8657, 08:45.72, circa 13 s prima della rotazione. L'avviso di 0,61 s rimane nel CSV e mostra la stessa coppia della prima inversione. Nessuna terza coppia. La continuità non dimostra che i punti coincidano con gli ultimi pali fisici. Restano da confrontare altre prove e posizioni indipendenti. Nessuna modifica al Rover.

## 7.3.16.3 · Mappa georeferenziata delle 16:45

La [mappa offline](../Visione/WEB/Mappa_permanente.html#singola) usa 604 posizioni RTK e 5.992 misure IMU. Su 2.364.371 raggi si contano 1.108.710 ritorni finiti oltre 80 mm, dei quali 1.107.832 proiettati. Sono esclusi 878 ritorni senza posa interpolabile. Il tempo è quello del pacchetto. Il calcolo interpola i FIX con intervalli fino a 1,5 s e la prua continua fino a 0,5 s. Compensa i 43 cm lungo la prua. La proiezione è planare, senza correzione di rollio e beccheggio.

Per questa prova si cercano quattro picchi trasversali entro 2 m dai limiti laterali del percorso. Le sezioni distano 1 m. Ogni stima richiede almeno 30 ritorni coerenti in almeno cinque intervalli da mezzo secondo. Si escludono gli scarti locali oltre 28 cm dalla mediana e i tratti con meno di quattro sezioni. Il centro è il punto medio tra due stime presenti nella stessa sezione, con larghezza tra 2,2 e 3,8 m.

| Corsia | Larghezza mediana stimata | Percentili 5–95 |
|---|---:|---:|
| Prima percorsa | 2,96 m | 2,80–3,04 m |
| Intermedia | 2,96 m | 2,90–3,08 m |
| Seconda percorsa | 2,97 m | 2,82–3,07 m |

Il primo centro presenta due interruzioni. La corsia centrale non è stata percorsa. La dispersione riflette anche le superfici intercettate a quota LiDAR. Mancano misure indipendenti degli assi dei pali. Le quattro estremità simulate sono esportate separatamente dai filari e non ne vincolano la lunghezza. Nessuna modifica alla traccia o alla guida.

## 7.3.16.4 · Ricentraggio virtuale

La [vista di confronto](../Visione/WEB/Mappa_permanente.html#ricentrata) usa i 453 punti di reference.points del registro guida. L'algoritmo corregge solo la componente trasversale rispetto all'asse principale del vigneto. Usa i centri delle corsie 1 e 3 filtrati su cinque sezioni, separatamente per ogni tratto continuo. Esclude scarti oltre 60 cm e correzioni inferiori a 1 mm. Mantiene un margine interno di 2 m dalle testate simulate, conserva 50 cm alle estremità della traccia e applica una transizione cubica di 3 m ai bordi e presso le lacune.

Il registro non delimita esplicitamente i raccordi. Per questo anello si controllano anche gli intervalli geometrici individuati con indici da zero 19–59 e 238–280 inclusi. Nel GeoJSON entrambe le zone, il primo e l'ultimo punto coincidono esattamente con il riferimento. Su 315 punti modificati la correzione mediana è 9,2 cm, la massima 24,5 cm. Altri 138 punti restano identici. Le misure descrivono gli spostamenti virtuali. Precisione in campo e percorribilità restano da verificare. Nessuna missione o comando generato.

## 7.3.16.6 · Riconoscimento offline dei pali e delle testate

Il generatore pali_guida.py riproietta le misure della prova delle 16:45 e cerca gruppi persistenti entro 32 cm dai quattro filari. Per i pali interni valuta compattezza e ripetizione temporale. Cerca un passo tra 4,60 e 5,00 m con tolleranza locale di 38 cm. Non genera pali mancanti nei vuoti. Scarta una sequenza se il suo punteggio medio non supera almeno del 15% quello dei gruppi esclusi, quando presenti. Le soglie sono sperimentali. La periodicità delle viti può produrre falsi positivi.

I filari 1–4 hanno rispettivamente 14, 15, 10 e 18 candidati interni. Per ciascun lato della mappa il generatore cerca una fascia terminale di 40 cm con almeno 100 ritorni in almeno 30 finestre da mezzo secondo e supporto verso l'interno. Richiede coerenza tra almeno tre filari. Trova due testate con quattro estremità ciascuna. Le distanze dai punti arancioni più vicini sono 0,49 e 0,78 m nella prima inversione, 1,33 e 0,30 m nella seconda. I due metodi condividono i dati e non costituiscono un riferimento fisico indipendente. Verificare su altre registrazioni e con pali identificati prima di usare queste ipotesi per pianificare manovre.

## 7.3.16.6.1 · Griglia interna dei pali

La griglia stima un passo comune tra 4,60 e 5,00 m, un'origine longitudinale e uno spostamento trasversale progressivo tra file. Richiede almeno nove candidati distribuiti su almeno tre filari e quattro colonne. Segue lateralmente i segmenti della mappa, senza colmare le interruzioni. Esclude 7 m per testata e i filari privi di entrambe le estremità.

Alle 16:45 il passo stimato è 4,799 m. Su 68 posizioni, 55 hanno un candidato della stessa fila entro 40 cm in pianta e 13 sono solo previsioni. Il riscontro usa i candidati della stessa registrazione che ha generato la griglia. Non misura l'accuratezza del riconoscimento né certifica la presenza fisica del palo. Solo osservazione offline.

## 7.3.16.6.2 · Testate durante le inversioni

Il palo finale è inclinato e coincide con una vite. Sono presenti tiranti e alcuni pali possono essere più grandi o in cemento. La singola scansione alla quota nominale di 74 cm non identifica materiale, inclinazione o base al suolo.

Il calcolo usa i ritorni nei due intervalli di svolta del CSV lunghi almeno 5 s, rispettivamente 71.165 e 71.672. La ricerca si estende per 7 m verso l'interno e 1,5 m verso l'esterno degli estremi stimati. Non impone il passo della griglia. Richiede almeno 40 ritorni entro 16 cm, 12 finestre da mezzo secondo e 15° di arco tra i percentili 5 e 95 dei punti di vista. Il percentile 90 delle distanze delle mediane temporali dal centro deve essere entro 14 cm. Si sceglie al massimo un candidato terminale entro 1,5 m longitudinali da ogni estremità.

Prima inversione, 4 candidati terminali e 5 gruppi interni. Seconda inversione, 3 candidati terminali e 6 gruppi interni. Sul terzo filare della seconda inversione i gruppi vicini sono dispersi o poco persistenti. La posizione rimane incerta. Gli altri gruppi possono includere piante o tiranti. Nessuna modifica alla griglia centrale o alla guida.

## 7.3.16.7 · Fusione offline dei registri sincronizzati

Dei 13 registri del pomeriggio, 10 superano la soglia di 3 m di estensione RTK. Sono esclusi quelli delle 15:42:22, 16:41:09 e 16:55:32. I 2.908.701 ritorni proiettati nei 10 registri alimentano la ricostruzione locale dei quattro filari e dei tre centri. Sono esclusi i flussi duplicati, gli export del browser e i file del mattino privi del medesimo registro sincronizzato. Nei primi due CSV manca memoria_json. Le inversioni sono ricavate dalla posizione in testata con escursione trasversale oltre 3 m.

La fusione conserva al massimo un voto per registro e punto. Due spezzoni contano insieme finché la traccia RTK non documenta un allontanamento di almeno 20 m dal punto tra i rispettivi FIX più vicini. È una stima prudenziale dei passaggi. Per i filari occorrono almeno due voti entro 20 cm dalla mediana trasversale. Per i pali si cerca un candidato della stessa fila entro 40 cm dalla posizione di riferimento. Il simbolo viola richiede almeno due voti tutti entro 40 cm dalla posizione mediana. Le stime dipendono dalla geometria delle 16:45 e possono includere viti.

| Gruppo | Riscontri ripetuti | Da verificare |
|---|---:|---:|
| 13 previsioni della griglia | 6 | 7 |
| 55 candidati della griglia | 53 | 2 discordanti |
| 7 candidati terminali | 5 | 2 |
| 11 gruppi interni alle testate | 4 | 7 |
| Terminale mancante | 0 | 1 |

Per l'ottavo terminale si cerca entro 1,5 m dall'estremo LiDAR. Il solo registro delle 16:41:35 propone un candidato a 1,26 m da tale estremo e 0,41 m dal punto arancione. Non costituisce una conferma. La [mappa permanente](../Visione/WEB/Mappa_permanente.html) è diagnostica, senza scritture sulle missioni o sui servizi del Rover.

## 7.3.17 · Confronto a parità di percorso

Da Visione eseguire `.\.venv\Scripts\python.exe -B confronto_pwm.py` dopo prepara_guida.py e mappa_filari.py. Il confronto usa gli export B (segmenti 1 e 2) e Guida (segmento 3), i registri sensori e gli scostamenti di bordo. Risultati in `risultati/guida_164512/confronto_pwm.json`. A duplica la prima parte di B. Nessun segmento con slider documentato a 50 o 70%.

| Corsia e lunghezza | Slider | Tempo | Media m/s | Scarto RTK mediano / P95 cm | Scarto LiDAR mediano / P95 cm | Variazione prua RMS ° | Variazione scarto RMS cm |
|---|---:|---:|---:|---:|---:|---:|---:|
| 3 · 74 m | 58% | 198,3 s | 0,373 | 3,52 / 5,59 | 6,97 / 17,87 | 1,76 | 1,48 |
| 3 · 74 m | 60% | 203,8 s | 0,363 | 1,85 / 4,16 | 7,92 / 18,26 | 1,87 | 1,46 |
| 1 · 8 m | 40% | 38,9 s | 0,205 | 4,39 / 5,40 | 8,81 / 12,04 | 0,86 | 0,98 |
| 1 · 8 m | 60% | 22,7 s | 0,353 | 2,29 / 3,87 | 18,99 / 23,31 | 1,68 | 1,30 |

Coordinate longitudinali della mappa da −61 a +13 m e da −57 a −65 m. Stesso verso in ogni coppia. Il tempo include le correzioni automatiche sul rettilineo geometrico. Sul tratto lungo la modalità rettilineo senza rallentamento copre il 73,5% e il 69,3% dei campioni rispettivamente. PWM mediano della media dei due comandi in tale modalità pari a 56,0% e 57,75%.

Si interpolano FIX e riferimento ogni 50 cm e si misura la distanza trasversale assoluta dalla traccia originale. Il LiDAR misura il centro della corsia rispetto al sensore. Si usa il valore assoluto della mediana firmata per metro, solo con supporto buono comune (71/74 e 8/8). Per la stabilità si calcola la radice della media dei quadrati delle variazioni di prua IMU e scarto trasversale firmato a passi di un metro. Questi indicatori comprendono correzioni e rumore dei sensori. Non isolano una frequenza di oscillazione.

Il 60% è il riferimento provvisorio per la fedeltà alla traccia, il 58% per la velocità media osservata. Un solo transito per condizione non consente di attribuire le differenze al PWM. Nessun cambio del profilo.

I [grafici interattivi](../Visione/WEB/Prestazioni_PWM.html) confrontano velocità e scarti per blocchi di 2 m, con un ultimo blocco di 1 m nelle due metà. Lo slider al 60% richiede una fascia nominale del 50–70%. Nei campioni rettilinei senza rallentamento esplicito, almeno un comando motore scende sotto il 50% in 81/698 campioni al 60% e 59/720 al 58% sui 74 m. Negli 8 m avviene in 179/179 al 40% e 18/84 al 60%. Sono comandi campionati, non misure di potenza meccanica né conteggi di episodi indipendenti.

## 7.4.1 · Ricentraggio dinamico offline

Il modello applica uno spostamento laterale relativo al percorso registrato. A ogni passo integra la velocità precedente per il seno della variazione di prua simulata. Riporta lo spostamento al centro del LiDAR, 43 cm avanti, interpolando la storia del modello al tempo della scansione. Non usa la mappa permanente né i campioni futuri.

Parametri sperimentali scelti per la simulazione. Solo rettilinei senza avvisi o rallentamenti, FIX valido, prua disponibile, velocità almeno 0,05 m/s, corsia buona e ritardo complessivo entro 350 ms. Dopo tre campioni coerenti il modello sottrae la mediana dell'errore simulato alla posizione laterale corrente. Limite dell'obiettivo ±25 cm, distanza di riferimento 1,2 m, prua relativa entro ±8° e variazione massima 8°/s. Quando la misura è esclusa, l'obiettivo relativo torna a zero e lo spostamento residuo può persistere. Una lacuna guida oltre 0,5 s azzera il modello.

| Avvio locale | PWM | Campioni validi / in centraggio | Mediana assoluta originale → simulata | P95 originale → simulato |
|---|---:|---:|---:|---:|
| 16:01:39 | 40% | 239 / 191 | 9,29 → 4,35 cm | 20,57 → 11,45 cm |
| 16:04:53 | 58% | 704 / 569 | 6,41 → 2,41 cm | 17,61 → 11,43 cm |
| 16:41:35 | 40% | 466 / 380 | 3,51 → 2,01 cm | 14,38 → 12,58 cm |
| 16:45:12 | 60% | 1.296 / 948 | 9,93 → 5,15 cm | 23,93 → 18,61 cm |

Gli altri due segmenti hanno zero e un campione valido. Le statistiche includono la fase di conferma e pesano per campione, diversamente dal confronto per distanza della fase 7.3.17. Alle 16:45 si contano 1.005 miglioramenti e 24 peggioramenti oltre 1 cm. Questi ultimi formano 10 sequenze consecutive. Il massimo peggioramento è 2,14 cm a circa 04:54. Le stesse osservazioni alimentano il modello e la valutazione. Non sono simulati slittamento, attuatori, variazioni della visibilità dei filari o risposta della guida RTK sulla nuova traiettoria. I risultati non convalidano la guida reale.

## 7.4.2 · Ricentraggio adattivo

Confronto sulle stesse letture valide della 7.4.1. La correzione è proporzionale alla mediana degli ultimi tre errori, con guadagno 1,2/(1+v) per v in m/s e filtro esponenziale con costante di tempo 0,35 s. Entro ±3 cm mantiene lo spostamento raggiunto. Se l'errore depurato dallo spostamento laterale è già entro la fascia, rilascia l'obiettivo verso zero. La prima variante tratteneva una correzione residua anche sul percorso centrato.

Si attenua l'obiettivo con transizione cubica nei 7 m prima e dopo i raccordi protetti, azzerandolo al loro interno. Le progressive stimate 5,41–22,50 m e 112,93–131,80 m derivano dai punti 19–60 e 238–281 del riferimento, su un anello di 216,63 m. Sono approssimazioni delle testate per questa traccia. Rimangono attivi i filtri di esclusione della simulazione base.

| Avvio e PWM | Mediana base → adattivo (cm) | P95 (cm) | Campioni peggiorati oltre 1 cm rispetto al registrato | Variazione RMS della prua virtuale per passo (°) |
|---|---:|---:|---:|---:|
| 16:01 · 40% | 4,35 → 7,65 | 11,45 → 20,36 | 0 → 0 | 0,607 → 0,306 |
| 16:04 · 58% | 2,41 → 3,19 | 11,43 → 11,91 | 13 → 2 | 0,733 → 0,644 |
| 16:41:35 · 40% | 2,01 → 2,66 | 12,58 → 13,02 | 23 → 10 | 0,529 → 0,358 |
| 16:45 · 60% | 5,15 → 5,88 | 18,61 → 20,65 | 24 → 4 | 0,755 → 0,635 |

Alle 16:45 i quattro peggioramenti residui appartengono a tre dei dieci episodi originari. I miglioramenti oltre 1 cm passano da 1.005 a 864 su 1.296 letture. La metrica di prua è la radice della media dei quadrati delle differenze successive di prua aggiuntiva sull'intero segmento, incluse le fasi inattive. Indica quanto interviene il modello, non misura le oscillazioni fisiche del Rover. Il modello adattivo è stato affinato su queste stesse prove. Manca una verifica indipendente. Nessuna modifica alla guida.

## 7.4.3 · Ottimizzazione offline

Tre zone morte (1, 2, 3 cm), tre costanti di tempo (0,20, 0,35, 0,50 s) e tre distanze di transizione (3, 5, 7 m). Sui tre segmenti delle 16:01, 16:04 e 16:41:35 si escludono le configurazioni che superano la variazione RMS di prua della 7.4.1 in un segmento o il totale dei campioni peggiorati oltre 1 cm della 7.4.2 rispetto alla registrazione. Fra le 7 combinazioni ammissibili si minimizza la media dei sei rapporti fra gli scarti simulati e quelli della 7.4.2, con uguale peso per mediana e P95 di ogni segmento. Risultato 0,9614 con 3 cm, 0,35 s e 3 m. Il punteggio più basso senza vincoli (1 cm, 0,20 s e 3 m) aggiunge 21 peggioramenti.

| Avvio | Mediana 7.4.2 → 7.4.3 in cm | P95 in cm | RMS prua virtuale per passo in gradi |
|---|---:|---:|---:|
| 16:01:39 | 7,65 → 6,43 | 20,36 → 19,96 | 0,306 → 0,364 |
| 16:04:53 | 3,19 → 3,19 | 11,91 → 11,91 | 0,644 → 0,647 |
| 16:41:35 | 2,66 → 2,59 | 13,02 → 12,68 | 0,358 → 0,402 |
| 16:45:12 | 5,88 → 5,88 | 20,65 → 19,84 | 0,635 → 0,655 |

Il giro delle 16:45 è escluso dalla selezione 7.4.3 ma era già stato usato per la 7.4.2. Su 1.296 campioni, rispetto alla 7.4.2, 48 migliorano di oltre 1 cm e nessuno peggiora di oltre 1 cm. Rispetto al registrato i peggioramenti oltre 1 cm restano quattro. Il risultato dipende dal modello e dalla geometria di questo anello. Nessuna modifica alla guida.

## 7.4.4 · Scenari problematici

Modello 7.4.3, segmento 3 dell'export guida delle 16:45, progressiva da 136 inclusa a 210 m esclusa. Le traslazioni sono parallele e costanti, positive verso destra. Non sono impulsi iniziali. Il modello applica il limite di ammissione di 50 cm alla misura di riferimento prima di sommare lo spostamento simulato. Il limite di 25 cm riguarda l'obiettivo della correzione.

Nel controllo di 30 s si usano tempi e velocità GPS registrati, moto rettilineo e due file ideali distanti 3 m. Le scansioni sintetiche a passi di 1° passano per estimate_lane. A ±20 cm restano 2,75 cm alla fine. A ±40 cm restano 15 cm. A ±60 cm tutte le 149 letture sono escluse e lo scarto resta invariato.

Nella seconda prova si traslano gli scarti misurati sul tratto reale, conservando la qualità, le interruzioni e gli stati di guida osservati. Lo scarto virtuale alla scansione è valutato anche quando la traslazione rende il campione inutilizzabile dal filtro. Il denominatore comprende 657 letture originariamente ammesse da measurement, incluse quattro poi escluse dalla simulazione senza traslazione. Le mediane sono assolute.

| Traslazione | Prima (cm) | Dopo (cm) | Letture accettate |
|---|---:|---:|---:|
| −60 cm | 53,82 | 53,48 | 208 |
| −40 cm | 33,82 | 20,02 | 643 |
| −20 cm | 13,82 | 5,57 | 653 |
| 0 | 7,41 | 3,87 | 653 |
| +20 cm | 26,18 | 12,52 | 653 |
| +40 cm | 46,18 | 35,59 | 445 |
| +60 cm | 66,18 | 66,18 | 10 |

Con riferimento a +20 cm, dal secondo 12 al secondo 15 si introduce una sola anomalia per volta. LiDAR assente, FIX degradato, ciascuna delle due file oscurata e falso segnale di pre-curva sospendono il ricentraggio per 15 campioni. Il residuo sale a 15,46 cm. Il centraggio riprende 0,59 s dopo la fine del disturbo. La falsa testata è simulata a livello del segnale di pre-curva, senza valutare il classificatore. Un cilindro di diametro 50 cm attraversa a 1,5 m davanti al sensore, occludendo i raggi. Le 15 stime di corsia rimangono valide. Non si verifica il riconoscimento di persone.

Le velocità sono riprodotte anche durante la perdita di FIX per isolare il modello laterale. Non si simulano supervisione, arresto, slittamento o nuove prospettive da una posa diversa. Questi risultati non definiscono una soglia di ingresso sicura.

## Riproduzione e prossime verifiche

1. **7.3.15** — Disponibile [Analisi guida](../Visione/WEB/Analisi_guida.html) per la prova delle 16:45. Aprire dal disco locale con i dati preparati come indicato nella [guida Visione](../Visione/README_Visione.md).
2. **7.3.16** — Prima analisi delle 16:45 completata. Restano le altre cartelle e il confronto con riferimenti fisici.
3. **7.3.17** — Primo confronto offline completato. Restano ripetizioni sullo stesso rettilineo, incluse le impostazioni mancanti dopo le verifiche di sicurezza.
4. **7.4** — Tre modelli confrontati offline. Resta la verifica su registrazioni nuove. Nessuna correzione automatica attiva sul Rover.

Resta separato il collaudo di YOLO dal vivo sul Raspberry con gli altri servizi attivi. Le prove su video registrati sono descritte nella [guida Visione](../Visione/README_Visione.md).
