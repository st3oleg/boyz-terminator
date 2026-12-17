# Telemetro LiDAR dal vivo e centraggio corsia

La pagina `/telemetro.html` del servizio Rover usa il COIN-D6 in sola lettura. Puoi aprirla direttamente tramite Tailscale Serve o usare il collegamento **Telemetro LiDAR** in Riproduzione sull'HP. La pagina non richiede una missione né una connessione di guida. Aprire il servizio web può attivare il servizio del Rover tramite il socket di sistema.

## Geometria di montaggio del Rover

Quote aggiornate il 17 dicembre 2026. Si usa il centro del telaio come origine, con verso positivo a destra, verso prua e verso l'alto. L'antenna e il LiDAR sono allineati lungo l'asse longitudinale.

| Riferimento | A destra | Verso prua | Quota verticale |
|---|---:|---:|---|
| Centro del telaio | 0 cm | 0 cm | Riferimento planimetrico |
| Centro antenna GNSS RTK | 0 cm | −5 cm | Riferimento per la differenza di quota |
| Centro LiDAR COIN-D6 | 0 cm | +38 cm | Meno di 2 cm sopra l'antenna |
| LiDAR rispetto all'antenna | 0 cm | **+43 cm** | Piano di scansione a circa 74 cm dal terreno |

La [calibrazione motori e tracce](calibrazione-motori-e-tracce.md) indica che l'antenna è centrata lateralmente e arretrata di 5 cm. La misura dell'operatore da centro a centro è di 43 cm e sostituisce la prima stima di circa 40 cm. La posizione del LiDAR rispetto al telaio si ricava da −5 + 43 = +38 cm. La differenza verticale è un limite riferito dall'operatore, non una quota esatta.

### Fase 7.3.12 · Compensazione geometrica nella memoria

[La memoria dei filari](../modules/lane_memory.py) trasforma la posizione RTK dell'antenna nella posizione del centro LiDAR. Usa la prua calibrata della bussola al momento di ciascuna osservazione. Quando registra un segmento o un'estremità usa il centro LiDAR di allora. Quando li ridisegna usa il centro LiDAR attuale. La misura diretta sul telemetro parte già dal sensore.

Per la proiezione piana, con prua θ misurata da nord in senso orario, le coordinate locali in metri sono

- Est LiDAR = Est antenna + 0,43 × sin(θ)
- Nord LiDAR = Nord antenna + 0,43 × cos(θ)

Con prua nord il LiDAR è 43 cm più a nord dell'antenna, con prua est è 43 cm più a est. La distanza di 38 cm si riferisce invece al centro del telaio. Il calcolo lascia invariati i dati GNSS, i file sensori, il confronto laterale LiDAR − RTK, la traccia e i comandi di guida. Per un futuro ricentraggio occorrerà riferire gli scarti allo stesso punto del telaio.

I [test della memoria](../tests/test_lane_memory.py) simulano la rotazione attorno al centro del telaio e verificano che le estremità e i segmenti conservino la posizione nel vigneto. Per il collaudo confrontare i medesimi pali prima e dopo rotazioni di 90° e 180°. La correzione è planimetrica. Restano da valutare l'effetto di rollio e beccheggio sui pendii, la differenza di quota inferiore a 2 cm e lo sfasamento temporale dei sensori.

## Prima misura

1. Tieni il Rover fermo, con trazione disabilitata. Chiudi il vecchio programma diagnostico `tests/test_lidar.py` sulla porta 8085 che usa la stessa seriale. Verifica che il palo intersechi il piano di scansione, circa 74 cm dal terreno.
2. Allinea un palo con la prua. Controlla che il punto compaia nel settore verde e che la lettura corrisponda alla distanza orizzontale misurata dall'asse del sensore alla superficie del palo. Ripeti cambiando distanza. Il valore frontale è il ritorno più vicino nel settore e nella scala scelti. Può appartenere a un altro oggetto.
3. Per misurare due pali scegli una scala che li comprenda entrambi. Tocca il ritorno A per fermare l'immagine, poi il ritorno B. A e B sono distanze dal sensore. A ↔ B è la distanza piana tra i due ritorni. Azzera conserva l'immagine ferma, Riprendi vista torna alle misure live.
4. Ripeti su più scansioni e annota eventuali punti intermittenti. Controlla il verso destra/sinistra e lo zero con un riferimento fisico. I ritorni sono sulle superfici, non sugli assi dei pali.

## Riferimenti del vigneto

L'operatore indica 4,80 m tra pali di ferro consecutivi, con tre piante intermedie e una pianta in corrispondenza del palo per ciascun tratto. L'interfaccia confronta la misura con 4,80 m senza correggerla né presumere che i punti siano pali. La spaziatura effettiva delle singole piante resta da verificare. La quota della persona e la corrispondenza tra immagine e raggi non sono state determinate.

## Centraggio corsia in osservazione

Apri il telemetro in una finestra visibile anche durante Riproduzione. Attiva **Centraggio corsia**. Il browser stima i filari verdi e la mezzeria gialla tratteggiata. La linea bianca indica la prua e il segmento arancione indica lo scarto laterale. Il calcolo usa la qualità minima selezionata. Raggio e settore frontale non cambiano la stima.

Lo scarto in metri è (distanza SX − distanza DX) / 2. Un valore positivo indica il LiDAR a destra della mezzeria. L'angolo positivo indica la prua orientata a destra rispetto ai filari. Verifica a Rover fermo le due distanze perpendicolari con un metro e controlla la posizione del sensore rispetto all'asse del telaio. La misura riguarda il centro del LiDAR. La guida resta indipendente.

Il modello cerca segmenti locali entro 6 m avanti e indietro, tra 0,45 e 2,65 m per lato. Confronta ipotesi ricavate da coppie di punti, con tolleranza laterale di 15 cm e un voto per fascia di 40 cm. Richiede almeno tre fasce per lato su almeno 2 m, con direzioni concordi entro 7°. Stima quindi due rette parallele ai minimi quadrati. Scarta larghezze fuori da 2,20–3,80 m e dispersioni quadratiche medie superiori a 11 cm per lato. Questi limiti sono sperimentali. I 3 m tra filari e i 4,80 m tra pali sono indicativi.

Un supporto buono richiede almeno cinque fasce su 3 m per lato e dispersione inferiore a 7 cm. Anche una stima con buon supporto può risentire di vegetazione, ostacoli o svolte. Il trattino indica stima assente. Nessun valore precedente viene riutilizzato.

**Salva CSV** esporta fino a 18.000 campioni recenti in memoria nella scheda, con ora UTC di ricezione del browser, misure, supporto o motivo di scarto e filtro qualità. Salva prima di ricaricare o chiudere. Vista ferma, scheda nascosta, funzione disattivata e perdita del collegamento interrompono la raccolta. La registrazione originale sul Rover resta invariata.

### Possibili ostacoli e limiti dei filari visibili

La vista disegna ogni segmento verde tra il primo e l'ultimo ritorno che sostiene la stima di quel lato. La mezzeria gialla copre solo la parte comune. Il limite visibile può dipendere da spazi tra le piante, occlusioni o portata. Da solo non conferma la fine fisica del filare.

Con **Possibili ostacoli in corsia** attivo, un pallino rosso evidenzia il ritorno più vicino di ciascun gruppo, anche a poppa. Il browser considera i punti visibili interni alla corsia stimata, con un margine di 35 cm dai due filari. Lungo la corsia considera l'estensione complessiva dei due lati più 50 cm alle estremità. Raggruppa punti collegati da passi fino a 40 cm. Le soglie sono sperimentali. Un punto isolato può essere rumore e due persone vicine possono formare un solo gruppo. Nessuna classificazione di persone o comando di arresto.

Senza una stima valida della corsia i marcatori rossi sono sospesi. Usano solo la scansione corrente. I pallini non cambiano gli scarti registrati. I CSV degli scarti non contengono i raggi necessari per ricostruire gli ostacoli.

### Fase 7.3.6 · Confronto con la traccia RTK

Tieni il telemetro visibile accanto a Riproduzione sull'HP. Il confronto compare durante la guida sulla traccia anche se la registrazione video è disattivata. Il servizio legge la posizione dell'antenna usata dalla guida e la proietta sulla normale destra del segmento alla progressiva corrente. Usa il ramo attivo anche se un altro filare è vicino. La misura di guida originale è una distanza senza segno e rimane invariata.

Entrambi gli scarti sono positivi verso destra nel senso di percorrenza. Se il LiDAR è 10 cm a destra della mezzeria e l'antenna 3 cm a sinistra della traccia, **LiDAR − RTK** vale +13 cm. Su un rettilineo con prua parallela ai filari e alla traccia, questo suggerisce una traccia a destra del centro. In curva va considerata la separazione longitudinale di 43 cm. Montaggio dei sensori, orientamento, vegetazione e tempi diversi possono contribuire alla differenza. Il valore non misura da solo la precisione RTK.

Il telemetro associa a ogni risposta l'ultimo FIX di guida entro 300 ms e nel limite della sessione. I punti LiDAR coprono gli ultimi 150 ms. L'abbinamento è approssimativo. Il confronto si sospende fuori traccia, durante manovre e recuperi, con prua oltre 35° dalla traccia o se il modulo della proiezione differisce di oltre 3 cm dalla distanza usata dalla guida. La differenza resta vuota anche senza corsia o se le direzioni di traccia e filari differiscono di oltre 10°. Le soglie riguardano il confronto in osservazione. Il registro può anche interpolare gli scarti secondo le regole della fase 7.3.14.

Il CSV aggiunge `rtk_dx_m`, `lidar_meno_rtk_m`, `eta_fix_ms`, `progressiva_m` e `confronto`. I campi mancanti restano vuoti. Per una prima verifica scegli un tratto rettilineo e controlla il supporto LiDAR e la continuità del FIX. Le verifiche locali usano dati simulati. Resta da controllare il confronto sul Rover.

### Fase 7.3.7 · CSV automatico sul Rover

Ogni avvio effettivo di Riproduzione web, inclusa una ripresa, avvia una nuova raccolta sul Rover. La sola validazione non crea file. Mantieni attiva la supervisione di Riproduzione. Puoi chiudere il telemetro e lasciare disattivata la registrazione video. Lo STOP termina la raccolta dopo la messa in neutro.

La cartella predefinita è `~/Documents/missions/scostamenti/` oppure `scostamenti/` sotto `ROVER_MISSIONS_DIR`. Il nome `Riproduzione_AAAA-MM-GG_HH-MM-SS_id.csv` usa l'ora di avvio in Italia e un identificativo distinto per corsa. Il servizio scrive il percorso nel journal con il prefisso `[SCARTI]`. Il CSV resta sul Rover, separato dagli allegati video e dalle missioni. Scaricalo prima di riavviare se il filesystem è in overlay volatile.

Il servizio riusa il lettore COIN-D6 e campiona a frequenza obiettivo di 5 Hz con qualità minima 0. I filtri del browser non influiscono. La prima scansione può essere incompleta. La stima e la scrittura avvengono in un thread di lavoro. I campioni mancanti non vengono ricostruiti. Il file viene chiuso dopo ogni gruppo di righe pronte. La fase 7.3.14 può trattenere temporaneamente righe in attesa del secondo FIX. In caso di errore di scrittura o spazio libero inferiore a 256 MiB il servizio interrompe il CSV e segnala il problema nel journal. Non cancella i file precedenti.

Il CSV usa UTF-8, virgola come separatore e punto decimale. `campione_utc` indica l'ora di campionamento sul Rover. `scarto_dx_m` indica lo scarto LiDAR, `rtk_dx_m` quello dell'antenna e `lidar_meno_rtk_m` la differenza. `eta_lidar_ms` indica l'età dell'ultimo pacchetto, `eta_fix_ms` quella del FIX valido. `traccia` identifica la missione. Controlla `supporto` e `confronto` prima di interpretare i valori. Un campo vuoto indica una misura indisponibile. Il pulsante Salva CSV continua a esportare solo la raccolta del browser.

Per verificare l'ultima corsa sul Raspberry esegui

```bash
cd ~/Documents/missions/scostamenti &&
ultimo=$(ls -t Riproduzione_*.csv | head -n 1) &&
head -n 4 "$ultimo"
```

In caso di errore consulta `journalctl -u terminator-rover.service -b --no-pager | grep -F '[SCARTI]'`.

### Fase 7.3.9 · Registrazione sincronizzata dei sensori

Durante Riproduzione web il Rover salva in `missions/scostamenti/` anche un file `Riproduzione_AAAA-MM-GG_HH-MM-SS_id.sensori.jsonl.gz`. Il nome di base coincide con quello del CSV della corsa. Non occorre aprire il telemetro o registrare il video.

Il file contiene righe JSON compresse in blocchi gzip concatenati. Si legge con `gzip.open` in Python oppure con `gzip -dc` su Linux. Le righe sono di tre tipi.

- `start` indica versione, missione, identificativo e ora di avvio.
- `frame` contiene GPS, IMU, elenco dei pacchetti LiDAR ricevuti dal campionamento precedente, perdite e anomalie. La lettura dei dati più recenti ha frequenza obiettivo di 20 Hz. Lo stesso FIX o campione IMU può ricomparire più volte. Distingui gli aggiornamenti con `last_update` e, per GPS, con `fix_utc_sod` in secondi UTC da mezzanotte. La posizione è quella dell'antenna. Roll, pitch, yaw e heading sono in gradi. Il campo `heading_deg` richiede la calibrazione della bussola.
- `stop` riporta il totale dei pacchetti salvati in `packets`, gli abbinamenti validi in `paired` e le perdite del buffer in `lost`. Se manca, verifica il journal. Il contatore non rileva perdite precedenti alla decodifica della seriale.

Ogni pacchetto contiene numero progressivo, tempo di ricezione Unix sul Rover in secondi, tempo monotono di pubblicazione e tutti i raggi decodificati in `samples` come terne di angolo in gradi, distanza in mm e qualità. Zero gradi indica la prua, 90° la destra. Una distanza nulla indica assenza di ritorno.

L'associazione temporale è software. `gps_dt_ms` e `imu_dt_ms` sono il tempo di ricezione del pacchetto meno il tempo dell'aggiornamento del sensore in millisecondi. Un segno negativo indica un aggiornamento successivo al pacchetto. Il campo `paired` richiede un FIX recente entro 300 ms, una prua calibrata valida e differenze assolute entro 300 ms per GPS e 100 ms per IMU. Anche i pacchetti esclusi rimangono nel file. Non viene interpolata la posa e non si assume che i sensori siano montati nello stesso punto.

Controlla il riepilogo a corsa conclusa con

```bash
cd ~/Documents/missions/scostamenti &&
ultimo=$(ls -t Riproduzione_*.sensori.jsonl.gz | head -n 1) &&
gzip -dc "$ultimo" | tail -n 1
```

Il journal usa il prefisso `[SENSORI]`. Sotto 256 MiB disponibili la scrittura si interrompe. Salva i file fuori dal Rover prima di riavviare se il filesystem è volatile. La frequenza e il carico reali richiedono un controllo sul Raspberry.

### Fasi 7.3.10 e 7.3.11 · Fine filare e memoria dei filari

Nel telemetro lascia attiva **Memoria dei filari** e seleziona un raggio di 10 o 15 m. I segmenti viola tratteggiati rappresentano osservazioni recenti. I punti arancioni indicano le due estremità stimate. La spunta nasconde o mostra lo storico senza cancellarlo. Durante la svolta il telemetro sospende le linee verdi, il centraggio e i marcatori rossi fino al riconoscimento di una nuova corsia stabile. La memoria non alimenta la guida o le misure del CSV automatico.

Il Rover aggiorna la memoria dalle richieste del telemetro e durante la raccolta automatica degli scarti di Riproduzione anche con la pagina chiusa. Il calcolo usa i ritorni disponibili senza il filtro qualità della pagina. Il servizio mantiene in RAM fino a 32 coppie di segmenti e 8 coppie di estremità per un massimo di 120 secondi. Il riavvio azzera la memoria. Le registrazioni precedenti non vengono caricate nella vista.

La proiezione usa coordinate locali est e nord e la prua della bussola. Serve un FIX RTK entro 1,5 s e una prua IMU calibrata entro 0,5 s. Se mancano, la vista sospende la proiezione. Questi limiti sono distinti dai 300 ms del confronto con la traccia. La memoria compensa i [43 cm tra antenna e LiDAR](#geometria-di-montaggio-del-rover). Il ritardo del FIX e gli errori della bussola possono spostare i segmenti durante la rotazione.

Per acquisire la corsia servono almeno tre osservazioni coerenti con supporto buono in almeno 0,35 s. Dopo aver visto entrambi i lati estendersi per almeno 2,5 m davanti e aver percorso almeno 1 m, il modello cerca due estremità entro 1,8 m in avanti. Le confronta con i punti più avanzati già osservati per evitare di scambiare un vuoto tra piante per la fine del filare. Tre osservazioni ravvicinate e compatibili producono **Possibile fine filare**. Una variazione della prua di almeno 25° rispetto alla corsia oppure il superamento di entrambe le estremità di oltre 50 cm conferma la stima recente. Una svolta senza evidenza sufficiente conserva lo storico senza aggiungere punti arancioni.

Le soglie sono sperimentali. I test sintetici coprono svolta, uscita rettilinea, ricomparsa dei filari, avanzamento lento, perdita di localizzazione e scadenza dello storico. Per eseguirli usa `python3 -B -m unittest discover -s tests -p test_lane_memory.py`. Verifica sul campo la corrispondenza tra i punti arancioni e gli ultimi pali. La memoria rappresenta superfici osservate dal sensore e non certifica la posizione dei pali.

### Esportazione della memoria anche in svolta

Il CSV della pagina e quello automatico in `missions/scostamenti/` includono `memoria_json`. Leggere la colonna con un lettore CSV e decodificare il contenuto JSON. Ogni riga conserva la memoria disponibile al campionamento anche se gli scarti correnti sono assenti.

- `lines` contiene i segmenti viola, ciascuno con due estremi `[[x1,y1],[x2,y2]]`. `ends` contiene i punti arancioni `[x,y]`. Le coordinate sono in metri rispetto al centro LiDAR del campione, con x positiva a destra e y positiva verso prua.
- `turning`, `approach` e `fix_ms` descrivono svolta, possibile fine filare ed età del FIX. `error` indica una proiezione sospesa. Il valore JSON `null` indica memoria non disponibile.
- Il CSV della pagina aggiunge `raggio_m` e `memoria_visibile` (1 oppure 0) per riprodurre la vista. Le coordinate includono anche la geometria fuori raggio. I due CSV hanno cadenze indipendenti. Le esportazioni precedenti a questa modifica restano prive dello storico.

### Fase 7.3.13 · CSV della prova da Riproduzione sull'HP

Alla pausa o a fine corsa seleziona la prova e usa **Scarica dati guida (CSV)** accanto a **Scarica traccia percorsa** prima di ricaricare la pagina. Il browser compone il CSV dai campioni ricevuti. Conserva gli indici dei segmenti, la sequenza e il numero di campioni mancanti. Il nome include la traccia, l'ora UTC e il PWM scelto. La dicitura PWMvariabile indica più valori e PWMND un valore sconosciuto.

Il file distingue PWM dello slider, obiettivo rettilineo, comandi SX/DX, velocità GPS e limiti. I PWM sono comandi inviati, senza misura della potenza elettrica né della velocità delle singole ruote. Lo stato rettilineo indica l'attivazione della regolazione dedicata. In sua assenza la dicitura curva indica una curvatura comandata in modulo superiore a 0,01 per metro. La distanza è la somma degli spostamenti tra FIX validi distinti. Durata e distanza escludono pause, salti di sequenza e intervalli superiori a 1,5 s.

Ogni campione può includere l'ultima riga degli scarti disponibile entro 350 ms. Confronta gli orari UTC e campione_utc per distinguere le due acquisizioni. Righe ripetute o assenti sono possibili. Le colonne vuote indicano dati mancanti. Conserva i file originali del Raspberry per analizzare tutti i raggi LiDAR e i campioni IMU.

### Fase 7.3.14 · Sincronizzazione degli scarti registrati

Il confronto diretto conserva il limite di 300 ms. In Riproduzione il registratore può completare una riga intermedia dopo il FIX successivo. Il telemetro dal vivo continua a mostrare soltanto il confronto diretto. La guida, la supervisione e il registro grezzo dei pacchetti mantengono le regole precedenti.

- Nel CSV guida dell'HP e nel CSV del Rover, `OK` indica il confronto diretto. `OK interpolato` indica una stima. Conta le due categorie separatamente. La traccia percorsa visualizzata sull'HP può aggiornarsi a blocchi con circa un secondo di ritardo.
- Per la stima si sottrae dall'ora del campione l'età mediana dei ritorni LiDAR validi della scansione. Si interpolano lo scarto RTK con segno e la progressiva tra due proiezioni valide che racchiudono tale istante. La separazione massima è 1,25 s. L'avanzamento ammesso è 0–1,5 m e la variazione della tangente è al massimo 10°. Non si ricostruiscono i singoli raggi in movimento.
- Si usa la prua calibrata più vicina nello storico IMU a 20 Hz, entro 100 ms. L'orientamento rispetto alla tangente interpolata deve rientrare in ±35° e concordare con la corsia entro 10°. Un campione di manovra o FIX non valido interrompe la coppia. Alla chiusura le righe senza secondo FIX restano senza stima.
- Il CSV sul Raspberry e gli scarti nel JSONL dell'HP riportano anche `metodo_rtk`, `ritardo_scansione_ms`, `dt_imu_ms` (scansione meno IMU) e `intervallo_fix_ms`. Per le stime `eta_fix_ms` rimane vuoto. I tempi si riferiscono alla ricezione sul Rover. L'interpolazione non corregge la distanza fisica fra antenna e LiDAR.

**Verifica del 17 dicembre 2026.** Il file B delle 16:01 include A. Prima dell’aggiornamento si contano 446 confronti diretti su 1.824 righe. Nella [prova successiva delle 16:45](prove-anello-2026-12-17.md) il CSV del Raspberry contiene 674 confronti diretti e 1.607 interpolati su 2.981 righe. Le prove coprono tratti e orari diversi. Restano da verificare la continuità fra i due metodi e l’accuratezza rispetto a riferimenti fisici.

### Registrazione completa da Riproduzione

Seleziona **Registra tutto** prima di partire. La modalità comprende la camera USB 1 e il LiDAR del pulsante video. I due pulsanti si escludono. Un avvio a corsa iniziata copre solo il periodo successivo per video e registro guida. La chiusura manuale del video lascia attivi gli scostamenti e i sensori automatici fino alla fine della riproduzione. Alla pausa attendi la conferma, poi seleziona di nuovo la modalità per il segmento successivo.

Conserva i tre gruppi di file del Raspberry.

- `missions/Riproduzione_*.json` con i FIX distinti e validi, gli orari, `capture.id` e l'indice `full_recording`.
- `missions/media/<capture.id>/` con `video.mkv`, `lidar.jsonl` e il file indicato da `full_recording.drive`. Il JSONL di guida contiene la traccia di riferimento, i parametri disponibili, le sequenze con posizione, prua, velocità GPS, PWM comandati, avvisi, connessione ed età delle correzioni RTCM. Per gli scostamenti usa la chiave `campione_utc`. Se manca, il campione non aveva una riga recente.
- `missions/scostamenti/` con il CSV e il registro compresso indicati da `full_recording.offsets` e `full_recording.sensors`. Il campo `sensor_id` identifica lo stesso segmento anche se il video inizia più tardi. I contatori di questi due file riguardano il segmento intero.

Verifica che i contatori avanzino. Un flusso assente o una perdita può rendere la registrazione parziale. Controlla anche gli eventi finali dei registri. La funzione è passiva. Non registra la seconda camera né i byte RTCM grezzi. I comandi PWM non misurano la rotazione delle ruote.

### Prima esportazione manuale del 17 dicembre 2026

Il file del browser `corsia-2026-12-17T13-38-55.711Z.csv` contiene 1.882 righe in 10 min 13 s, con interruzioni fino a circa 114 s. Le percentuali descrivono i campioni disponibili, non la copertura temporale continua.

| Misura | Campioni | Risultato |
|---|---:|---:|
| Corsia riconosciuta | 1.782 | 94,7% |
| Larghezza mediana | 1.782 | 3,01 m |
| Mediana dello scarto assoluto LiDAR | 1.782 | 9,97 cm |
| Mediana dello scarto assoluto RTK | 358 | 2,99 cm |
| Differenza con segno LiDAR − RTK, mediana | 338 | −7,12 cm |

In 1.492 righe il confronto era in attesa di un FIX recente. Questo conteggio da solo non identifica la causa. I due scarti assoluti riguardano campioni e riferimenti diversi. Il CSV non permette di ricostruire la posa durante la svolta. Per riesaminare una nuova corsa conservare anche il file sensori associato.

### Ricentraggio facoltativo dopo la registrazione

**Proposta futura.** Dopo una prima registrazione rapida, offrire una scelta limitata alla singola traccia. L'opzione resta disattivata per impostazione iniziale e non viene ereditata dalle registrazioni successive.

1. **Mantieni la traccia registrata** conserva i punti originali senza correzioni.
2. **Ricentra questa traccia** calcola automaticamente una versione corretta dei tratti di corsia affidabili, dopo la compensazione geometrica e temporale. Proporre un'anteprima delle differenze e conservare la versione originale per il ripristino.
3. Per la sola traccia selezionata, consentire la sostituzione dei punti dopo verifica di continuità, ingombro, geofence e margini. Conservare testate, inversioni, raccordi e tratti incerti. I filari ricordati da soli non giustificano una correzione.

La scelta riguarda la modifica dei dati dopo la corsa. Oggi la spunta **Memoria dei filari** regola soltanto la visualizzazione. La guida e le missioni salvate restano invariate.

### Verifiche locali

Esegui `node tests/test_telemetro_lane.cjs` per i casi sintetici. Passa uno o più percorsi JSONL per simulare il campionamento a 5 Hz con finestre di 150 ms. Il test scrive un CSV per cartella in `Visione/risultati`. Sui segmenti A–D del 17 dicembre 2026 la stima era disponibile in 1.769 finestre su 2.478. La precisione assoluta richiede ancora una prova sul campo.

La versione Python ha riprodotto gli stessi scarti alla precisione del CSV e le stesse finestre senza misura sui quattro segmenti, usando gli stessi raggi in ingresso. Esegui `python3 -B -m unittest discover -s tests -p 'test_replay_offset*.py'` per verificare la registrazione simulata. Frequenza e carico sul Raspberry restano da misurare.

## Dati e limiti

`GET /api/lidar/live` restituisce angoli in gradi rispetto alla prua, distanze in millimetri, qualità grezza e anzianità in millisecondi. L'anteprima conserva l'ultimo campione per settore di mezzo grado nei 150 ms precedenti e scarta distanze fino a 80 mm. Non è una scansione istantanea. Il browser sospende le richieste a vista ferma o scheda nascosta e scarta dati in ritardo. In caso di assenza di punti, controlla scala, qualità, altezza e riflettività del bersaglio. Un oggetto basso può restare invisibile.

Un lettore condiviso apre `ROVER_LIDAR_PORT` (predefinita `/dev/ttyUSB0`) a 230400 baud quando serve. La registrazione riceve tutti i campioni senza filtro grafico e conserva il formato JSONL. Senza registrazione il lettore rilascia la porta circa due secondi dopo l'ultima richiesta. Più schede usano lo stesso lettore. Nessuna funzione di identificazione, fusione con la camera o arresto è attiva nel telemetro.

Verifica senza hardware con `python -m unittest discover -s tests -p test_lidar_live.py`.

## Avvio automatico sul Raspberry

Con il Rover fermo, il socket del Rover già installato e Tailscale autenticato, dalla cartella del repository esegui una volta sul filesystem persistente:

```bash
bash deploy/systemd/install-telemetro.sh
```

L'installazione abilita Tailscale, il socket del Rover e `terminator-telemetro.service`. Ripeti l'installazione se cambia il file dell'unità. La configurazione è riservata alla tailnet. L'unità gestisce soltanto i due percorsi HTTPS sulla porta 443 elencati sopra. Prima di installarla verifica che siano disponibili o già assegnati al telemetro. La configurazione degli altri percorsi, inclusi WebRTC su 8443, video e controllo, rimane invariata.

[Serve in background](https://tailscale.com/docs/reference/tailscale-cli/serve#effects-of-rebooting-and-restarting) conserva i percorsi ai riavvii. Il servizio systemd li riapplica al boot e riprova dopo 30 secondi in caso di errore. Lo stato atteso è `active (exited)`. Il socket avvia il server su richiesta. Il browser apre il flusso di misure quando visualizzi il telemetro. L'installazione non avvia una registrazione né una missione.

Per diagnosticare un errore:

```bash
systemctl status terminator-telemetro.service --no-pager
sudo journalctl -u terminator-telemetro.service -b -n 20 --no-pager
sudo tailscale serve status
curl -fsSI http://127.0.0.1:8080/telemetro.html
```

Per rimuovere soltanto l'automazione e i due percorsi:

```bash
sudo systemctl disable --now terminator-telemetro.service
sudo tailscale serve --https=443 --set-path=/telemetro.html off
sudo tailscale serve --https=443 --set-path=/api/lidar/live off
```
