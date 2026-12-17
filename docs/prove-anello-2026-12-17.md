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

## Lavoro ancora aperto

1. **7.3.15** — Riproduzione grafica offline di mappa, video, raggi, memoria e comandi sullo stesso asse temporale.
2. **7.3.16** — Analisi cartella per cartella, iniziando dalle 16:45. Controllare perdite, continuità fra stime e misure dirette, stabilità dei filari viola, estremità arancioni e riaggancio.
3. **7.3.17** — Confrontare passaggi omogenei sullo stesso tratto a PWM diversi dopo le verifiche di sicurezza. Separare rettilinei, curve e raccordi. Misurare velocità, errore laterale e oscillazioni.
4. **7.4** — Proporre, dopo la registrazione, il ricentraggio facoltativo della singola traccia. Conservare l’originale. Nessuna correzione automatica della guida è attiva in questa fase.

Resta separato il collaudo di YOLO dal vivo sul Raspberry con gli altri servizi attivi. Le prove su video registrati sono descritte nella [guida Visione](../Visione/README_Visione.md).
