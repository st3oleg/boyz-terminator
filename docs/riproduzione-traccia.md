# Riproduzione traccia

**Aggiornato il 5 dicembre 2026.** Il 2 dicembre, nel pomeriggio, l'operatore ha riportato il primo giro ad anello chiuso all'incirca con la riproduzione dall'HP. Il registro del Codice 0 conserva l'esito, i push e le modifiche successive da collaudare. [Codice 0 di inizio dicembre](codice-0-inizio-dicembre.md)

## Prova dalla pagina Riproduzione dell'HP

La prua usata per sterzare proviene dal WT9011DCL in modalità 9 assi, corretta per il montaggio e il nord vero. Prima della prima prova esegui [installazione, calibrazione e collaudo a bordo](witmotion-wt9011dcl-raspberry.md#5-installare-il-lettore-usato-dal-servizio-rover).

Con HP e Rover aggiornati, scegli la missione e il geofence in **Gestione**. L'Hub verifica la geometria e invia la coppia approvata al Rover usando il token del dispositivo. Per quella riproduzione il Rover usa il perimetro approvato e il margine del profilo locale `profilo_guida.json`. Prima della prova verifica il margine di arresto sul campo, scollega l'apparato di taglio e tieni accessibile l'arresto fisico. Il monitor ostacoli a bordo resta indisponibile.

1. Dalla Mappa Live apri **Gestione**. Scegli una missione dall'archivio HP e un geofence salvato. Per modificare la traccia, usa **Modifica traccia** e conferma con **Salva copia**. Premi **Valida e vai a Riproduzione**. La plancia mostra il geofence approvato e verifica ancora posa, raccordo e margine sul Rover. Per cambiare perimetro, ferma la corsa e torna in **Gestione**. Se il Rover viene riavviato o la selezione scade, conferma di nuovo la coppia in **Gestione**. [Pagina Gestione](https://stefano-hp-notebook.taildc6798.ts.net/gestione.html)
2. Premi **Collega Rover** e allinea il Rover verso l'inizio della missione. Un tocco su **WASD** o sui pulsanti imposta subito il gradino, come in Autopilota. Il valore resta impostato al rilascio. I motori aspettano 0,3 s di stabilità della richiesta, poi raggiungono il gradino con una rampa di 1 s. Fermati con **Spazio** o **STOP manuale**. La validazione acquisisce due nuovi FIX RTK a motori fermi e verifica che la prua della bussola calibrata sia recente.
3. La tolleranza di ingresso nella traccia è di 5 m. Il raccordo può iniziare più lontano.
4. Con il Rover ancora fermo, premi **Valida con la posizione attuale del Rover**. Il raccordo valido compare tratteggiato in arancione. Le spunte indicano l'esito di posizione e orientamento. Il pannello **Riproduzione supervisionata** mostra collegamento, traccia, geofence, profilo, RTK, RTCM, bussola e raccordo. In caso di blocco, leggi il controllo in rosso o il motivo sotto il pulsante.
5. Premi **Avvia riproduzione** una volta. Premi **STOP** oppure **Esc** per terminare. La corsa prosegue con la scheda in secondo piano finché il browser risponde al Rover. Se chiudi la pagina o il collegamento si interrompe, la riproduzione si ferma. Il browser mostra un avviso se rileva un'interruzione prolungata di 2 s. L'arresto a bordo segue i propri tempi di controllo.

La **Vista di guida** mostra il Rover, la traccia vicina in azzurro e una freccia gialla che segue la curvatura comandata verso il bersaglio Pure Pursuit. Usa il modello del telaio di Webots semplificato. A fine corsa conserva l'ultimo fotogramma e mostra il motivo dell'arresto.

## Controlli di arresto dalla pagina HP

Le soglie descrivono la guida supervisionata dall'HP e il profilo Rover salvato nel repository. L'anteprima locale e il controllore da terminale hanno regole proprie. La validazione blocca l'avvio prima di inviare comandi di trazione. In marcia la pagina mostra subito un avviso per le condizioni transitorie. Una lettura oltre la soglia di rallentamento riduce il comando. Un sensore indispensabile indisponibile o una violazione di sicurezza osservata portano subito i comandi a zero. Il Rover termina la corsa solo se la condizione dura oltre **1 s** e riprende dalla rampa se i dati tornano validi. Per una velocità eccessiva servono anche almeno **due campioni distinti** oltre soglia della stessa fonte. Anche per errore laterale, geofence e incoerenza della prua il blocco definitivo richiede conferma da un nuovo FIX. I comandi di arresto, la perdita di supervisione e la validazione iniziale seguono i rispettivi controlli.

L'aggiornamento del 5 dicembre aggiunge nuove soglie di velocità, conferma temporale e un limite laterale di **1 m** sulla traccia. Durante **Aggancia da qui** misura lo scostamento nel raccordo e nella svolta. Il precedente commit Rover `7abcb4f` fermava il raccordo se lo scostamento supera **1 m**. La svolta finale nello stesso commit usa la soglia della traccia di **3 m**.

| Fase | Controllo | Parametri e condizione | Effetto |
| --- | --- | --- | --- |
| Validazione | Missione | **2–10.000 punti** in ingresso e almeno **2 posizioni distinte**. Coordinate valide, punti registrati con **RTK FIX**, timestamp presenti in ordine crescente, salto massimo **5 m** tra punti. I waypoint dell'editor usano il formato `edited` e sono senza dati di acquisizione. | Rifiuta una traccia con geometria o dati non validi. |
| Validazione e guida | Geofence e margine | Polygon GeoJSON semplice e senza fori approvato dall'Hub. Traccia, raccordo e posizione rispettano il margine del perimetro approvato. Margine minimo accettato **0,75 m**, margine del profilo **1 m**. La traccia è verificata con campioni distanti al massimo **0,25 m**. Il raccordo rettilineo verifica tutto il segmento con una riserva pari a metà dell'intervallo tra campioni. | Rifiuta la geometria fuori margine. In guida ferma il Rover se la posizione esce dal perimetro o si avvicina al bordo oltre il margine. |
| Validazione | Profilo motori | Profilo leggibile, ruote e arresto fisico confermati, curve PWM–velocità valide per entrambi i lati. Crociera **0,27 m/s**, velocità massima **0,50 m/s** (tetto ammesso per il profilo **0,70 m/s**), PWM **40–70% per lato attivo**, rampa **20 punti PWM/s** sopra la soglia di trazione (minimo ammesso **5 punti/s**), carreggiata impostata **0,68 m**. Le soglie di rallentamento devono essere positive e inferiori al rispettivo limite. | Rifiuta un profilo non valido e vincola velocità, PWM e rampa di guida. |
| Validazione e avvio | Trazione disponibile | Motori a zero, driver disponibile, trazione reale abilitata, registrazione e comandi di trazione interrotti. | Attende o rifiuta la preparazione. Una corsa già attiva mantiene il controllo fino al rilascio. |
| Validazione e avvio | Posa ferma | Entro **5 s** servono **2 nuovi FIX** a motori a zero e distanti al massimo **0,15 m**. La posa al momento dell'avvio può differire al massimo **0,50 m**. Il riferimento ha una validità massima di **120 s**. | Blocca l'avvio e richiede una nuova validazione se la posa non è confermata, si sposta o scade. |
| Validazione | Misura GNSS manuale di compatibilità | Solo nel flusso precedente. Misura di **10 s**, almeno **5 campioni FIX**, percorso di almeno **1 m**, scostamento dalla retta al massimo **0,15 m**, confronto con la bussola entro **15°** se previsto. | Rifiuta il riferimento manuale incoerente. Nel flusso attuale la posa si conferma a Rover fermo. |
| Avvio ordinario | Ingresso dalla partenza | Tolleranza di ingresso **5 m**. Oltre quella distanza, verifica del raccordo verso il primo punto. Scarto angolare massimo **45°** tra raccordo e direzione richiesta, sia alla partenza sia all'ingresso quando applicabile. | Blocca la partenza se non trova un ingresso percorribile in avanti. |
| Ripresa | Punto salvato e compatibilità della posa | Punto recuperabile dopo la disconnessione per **10 min**. Posa ferma entro **0,30 m** di lato e fra **−0,20 e +2,00 m** lungo la prua del punto salvato. Ricerca un ingresso distante almeno **1 m** dalla posa, nei successivi **3,2 m** lungo la traccia. Tolleranza d'ingresso **0,50 m**, allineamento massimo **45°** quando richiesto. | Blocca la ripresa se manca un punto salvato o la nuova posa è incompatibile. Per scegliere un altro ingresso si usa **Aggancia da qui**. |
| Aggancio | Punto vicino e raggiungibile | Proietta la posa sul ramo più vicino e prova ingressi ogni **0,50 m** fino a **8 m** di avanzamento lungo la traccia. Negli anelli chiusi attraversa anche la giunzione. Sceglie il raccordo più breve fra quelli verificati, fino a **10 m** di lunghezza, con raggio minimo di circa **1 m**. A parità di lunghezza preferisce l’ingresso più vicino alla tangente. Il Rover verifica tutto il raccordo e la possibilità di proseguire in avanti sulla traccia. | Rifiuta l'aggancio se nessun punto utile o raccordo rispetta queste condizioni. |
| Validazione e guida | RTK FIX | Stato **FIX** e campione con età fra **0 e 1,5 s**. | Blocca la validazione o arresta se il FIX manca, è obsoleto o la posizione è invalida. |
| Validazione e guida | Correzioni RTCM | Collegamento attivo e ultima correzione fra **0 e 4 s**. | Blocca o arresta se manca il collegamento o il dato è scaduto. |
| Validazione e guida | Bussola WT9011DCL | Prua calibrata valida, età fra **0 e 0,5 s**. | Blocca o arresta se la prua manca, è scaduta o la calibrazione è indisponibile. |
| Guida in avanti | Coerenza tra prua e spostamento | Con la bussola, il confronto usa uno spostamento tra FIX di almeno **0,25 m**. Uno scarto di **90° o più** tra spostamento misurato e prua segnala moto incompatibile. Con RMC di almeno **0,50 m/s** e corso recente (**1,5 s**), si controlla anche uno scarto superiore a **45°** quando lo conferma la direzione misurata tra FIX recenti. | Arresta se GNSS e bussola non concordano. Durante una rotazione la prua segue i controlli della manovra. |
| Guida | Orologio e intervallo fra FIX | Timestamp di ricezione e intervallo GNSS utilizzato devono crescere. L'ora UTC GGA, quando fornita, deve essere valida e lo scarto tra intervalli di ricezione e GNSS deve restare entro **1,5 s**. | Arresta se l'intervallo è incoerente, evitando di basare la velocità su tempi non validi. |
| Guida | Velocità calcolata fra FIX | Distanza tra due FIX divisa per l'intervallo. Rallentamento oltre **1,20 m/s** e soglia di stop **1,50 m/s**. | Mostra un avviso, riduce il comando e mette a zero oltre soglia in attesa di conferma. Il messaggio mostra anche RMC, ultimo PWM e durata dell'intervallo. |
| Guida | Velocità GNSS RMC | Lettura usata entro **1,5 s**. Rallentamento oltre **1,50 m/s** e soglia di stop **2,00 m/s**. Una velocità negativa attiva il neutro cautelativo. | Applica un secondo limite indipendente. Se entrambi richiedono un rallentamento, prevale il comando più restrittivo. |
| Raccordo e traccia | Errore laterale | **1 m** nei raccordi di avvio, ripresa e aggancio e sulla traccia. L’eventuale allineamento finale a una ruota applica i controlli di spostamento e geofence della rotazione. | Mette a zero quando supera la soglia attiva. Dopo più di **1 s** e un nuovo FIX che conferma l'errore durante la percorrenza della traccia, avvia il riaggancio automatico. |
| Guida | Bersaglio e direzione d'ingresso | Bersaglio dietro al Rover (**90° o più**) quando è richiesto un bersaglio in avanti e la rotazione è indisponibile. A fine raccordo rettilineo la prua deve rientrare entro **45°** dalla direzione del raccordo. | Arresta se la transizione o il bersaglio sono incompatibili con la prua. |
| Svolta finale | Aggancio con una sola ruota | Riferimento nominale al centro **0,05 m/s**, con soglia di trazione **40%** sul lato attivo. Una ruota avanza e l’altra resta a zero. Allineamento alla tangente entro **20°**. Traslazione ammessa fino a **carreggiata + 0,35 m** (con il profilo attuale **1,03 m**). La ricerca riserva anche **0,50 m** di tolleranza oltre al margine e allo spazio di svolta quando necessario. | Rifiuta la manovra se manca spazio. A svolta completata comanda zero e passa alla traccia. Un superamento della tangente fuori tolleranza ferma la manovra. |
| Rotazione sul posto | Geometria e profilo | Per le ruote in versi opposti servono entrambe le curve di retromarcia. In guida web, quando disponibile, inizia da **45°** di errore e finisce entro **20°**. Traslazione massima **0,35 m** e stessa riserva oltre al margine geofence. | Impedisce una rotazione senza profilo o senza spazio. Se il telaio supera il limite di traslazione, interrompe la manovra e tenta il riaggancio automatico. |
| Rotazione | Coerenza e durata | Parte da **40% PWM** su ogni ruota attiva. Se la bussola rileva meno di **5°** nella direzione richiesta per **3 s**, prova i gradini **50%, 60%, 70%** senza superare il limite del profilo. La rampa resta attiva sopra il 40%. Durata massima **15 s**. | Tenta il riaggancio automatico se manca progresso al gradino massimo, scade il tempo o la svolta finale supera la tangente. La rotazione opposta e la perdita delle condizioni di sicurezza applicano i normali controlli di arresto. |
| Guida | Trazione senza avanzamento | Progresso atteso **0,20 m**. Dopo **1,5 s** senza progresso applica recupero con riferimento **40%**. Dopo **3 s** può tentare i gradini **50%, 60%, 70%** da fermo, con la rampa attiva e **3 s** per ciascun gradino. Sulla traccia può allargare la curva con riferimento **40%** alla ruota interna. Se i gradini non sono disponibili, arresta dopo **6 s** senza progresso. | Il Rover usa RMC e FIX freschi per confermare che sia fermo prima di aumentare il PWM oltre il limite ricavato dalla curva di marcia. Mantiene i controlli sulla velocità misurata e torna al comando normale appena rileva movimento. Se il Rover resta fermo, arresta la trazione. |
| Avvio e guida | Presenza, collegamento e ciclo | Risposte valide entro **0,8 s**. Scadenza oltre **2 s** dall'invio dell'ultima richiesta con risposta valida. Stop su WebSocket chiuso o errore di invio. Ciclo nominale **0,2 s**, ritardo massimo **1 s**, incremento di rampa calcolato su un massimo di **0,5 s**. | Arresta su perdita di supervisione o ritardo del controllore. |
| Guida | Arresto richiesto o guasto | **STOP**, **Esc**, **Spazio** per la pausa, passaggio alla teleoperazione, attivazione del dry-run, servizio in arresto, guasto del driver o errore interno. | Comanda il neutro e rilascia la trazione. La pausa può conservare il punto di ripresa. |
| Traccia aperta | Arrivo o durata | Meta entro **0,50 m** e, quando disponibile, residuo entro **0,50 m**. Durata base: il maggiore fra **120 s** e **30 s + 1,25 × lunghezza / crociera**. L'eventuale raccordo aggiunge **20 s + 1,25 × lunghezza raccordo / crociera**. L'aggancio con bussola aggiunge **15 s**. | Arresta a destinazione o allo scadere del tempo massimo. La fine del solo raccordo passa alla svolta o alla traccia. |
| Anello chiuso | Ripetizione continua | Partenza e arrivo coincidono. Durante la marcia il bersaglio prosegue oltre la giunzione e i metri rimanenti si riferiscono al giro corrente. | Dopo l’avvio ripete i giri fino a STOP, pausa o arresto di sicurezza. Restano attivi la supervisione e i controlli di sensori, velocità e geofence. |

Durante l'aggancio a una ruota, il log di guida riporta una previsione della posa per i successivi **0,2 s** al massimo. Usa **3,05°/s** in entrambi i versi e riparte a ogni calcolo dall'ultimo yaw della bussola e dall'ultima posizione RTK. La previsione scade con il campione della bussola. L'allineamento e i controlli di arresto usano le misure dei sensori.

Nella prova **GIRO**, con il profilo precedentemente in uso, il blocco velocità tra FIX ha confrontato **0,627 m/s** con il limite di **0,500 m/s**, su un intervallo di **1,000 s**. Il valore **RMC 0,942 m/s** era sotto la propria soglia di stop di **2,00 m/s**. I **50/38%** sono gli ultimi PWM comandati. Per capire se il mezzo abbia accelerato o se ci sia stato un salto del FIX, confronta i campioni della corsa e la riga finale `stop` del JSONL.

Durante la riproduzione automatica dall'HP, ogni richiesta di presenza accetta una risposta entro 0,8 s. Il watchdog interrompe la trazione se passano oltre 2 s dall'invio dell'ultima richiesta che ha ricevuto una risposta valida. Se scade il comando di presenza, la riga `[REPLAY] Diagnostica presenza` nel journal riporta richieste, risposte accettate o scartate e tempi misurati.

L'invio delle richieste di presenza è separato dal ciclo di guida. Un invio lento non ritarda l'aggiornamento dei motori. Se l'invio va in timeout, se scade la presenza oppure se il ciclo di guida dall'HP supera 1 s fra due aggiornamenti, il Rover comanda l'arresto. Sopra la soglia di trazione, ogni incremento dei PWM è limitato a quello di 0,5 s di rampa. Un lato fermo inizia direttamente alla soglia del profilo. Se il limite di velocità corrente è incompatibile con la soglia di trazione, il Rover comanda zero.

In caso di errore sui dati, il pannello evidenzia il sensore e il motivo e, quando disponibile, mostra l'età misurata.

Sul Raspberry i tempi di presenza sono in `/home/terminator/Documents/modules/web_replay.py`. I limiti del ciclo e dell'errore laterale sono in `/home/terminator/Documents/modules/follow_route.py`. Le soglie dei sensori sono in `/home/terminator/Documents/modules/route_replay.py` e quelle di velocità, PWM e margine sono in `/home/terminator/Documents/profilo_guida.json`.

Per diagnosticare un arresto, leggi **Motivo blocco** e cerca le righe `[REPLAY]` nel journal del servizio.

```bash
sudo journalctl -u terminator-rover.service --since today --no-pager | grep -F '[REPLAY]'
```

## Riprendere dopo un arresto

Aprire `/automatico.html` sul Raspberry richiede lo stop della riproduzione e il rilascio della trazione. Attendi **Comandi disponibili** prima di usare i comandi motore. Il passaggio lascia disponibile il punto di ripresa della missione, se già acquisito.

Dopo un arresto, **Riprendi traccia** usa l'ultimo avanzamento confermato. Il Rover verifica due nuovi FIX a motori fermi e calcola il raccordo dalla posa ferma confermata. Cerca un punto distante almeno 1 m dalla posa attuale, entro i successivi 3,2 m lungo la traccia. L'orientamento salvato resta utilizzabile se è recente e lo spostamento a fine arresto è compatibile con la direzione salvata. Se sposti il Rover oltre la finestra del punto salvato, usa **Aggancia da qui** dalla nuova posa. Se cade il WebSocket, **Collega Rover** recupera il punto di ripresa in memoria per un massimo di 10 minuti. Al settimo arresto automatico della stessa missione la pagina mostra un avviso.

Il validatore confronta la direzione del muso e quella iniziale della traccia con la retta di raccordo. Accetta uno scostamento fino a 45°. Il margine dal geofence si misura lungo tutta la retta. Il controllo posizione mostra lo spostamento GNSS rispetto alla posa di riferimento e il limite di 0,50 m. Per una ripresa dal punto salvato, il riferimento di posizione è il nuovo FIX confermato a motori fermi. La conferma della posa ha una validità massima di 120 secondi. Dopo la scadenza, ripeti la validazione.

## Agganciare la traccia dalla posa attuale

**Riprendi traccia** continua da un avanzamento già salvato e verifica che la nuova posa sia compatibile con quel punto. Usa **Aggancia da qui** per scegliere un nuovo ingresso a metà traccia dopo un riposizionamento. Serve il software aggiornato sia sul Rover sia sull'HP.

1. Porta il Rover a mano in una posizione da cui possa raggiungere in avanti il ramo desiderato e fermalo.
2. Seleziona missione e perimetro in Gestione. All’apertura di Riproduzione il Rover conferma la posa a motori fermi e cerca un ingresso in avanti vicino alla posizione attuale. Puoi ripetere la ricerca con **Aggancia da qui**. La mappa mostra il raccordo verificato. Il Rover segue la curva verso l’ingresso con tolleranza di **0,50 m** e completa l’allineamento mentre segue la traccia. Se il raccordo non è percorribile dalla posa attuale, la validazione blocca l’avvio. Il pulsante **Valida con la posizione attuale del Rover** resta disponibile per preparare l’ingresso dalla partenza.
3. Controlla il metro di aggancio mostrato nella plancia e l'eventuale raccordo sulla mappa. Premi **Avvia riproduzione** per percorrere solo la parte della traccia successiva all'aggancio. La validazione lascia i motori a zero.
4. Se non c’è un raccordo percorribile entro 10 m, avvicina il Rover al ramo desiderato. Se direzione o geofence impediscono il raccordo o la svolta finale, cambia posizione o allineamento e valida di nuovo.

A un incrocio più rami possono essere vicini. Controlla sulla mappa quale tratto è stato scelto prima di avviare.

La svolta di aggancio usa le curve motore in avanti. Richiede spazio dal confine per una traslazione fino alla carreggiata più **0,35 m**, oltre al margine di guida. La manovra si arresta anche in caso di rotazione opposta, stallo o durata oltre **15 s**.

## Rotazione sul posto

La bussola WT9011DCL fornisce la prua attuale del Rover. Il bersaglio scelto su traccia o raccordo può trovarsi anche a **180°**. Il Rover valida il raccordo e il margine dal geofence, ruota sul posto se l'errore verso il bersaglio raggiunge **45°** e riprende la guida quando l'errore angolare scende entro **20°**. Vicino all'inizio proietta la posa solo sui primi **5 m** del percorso per scegliere un punto utile in ordine di traccia.

La rotazione richiede `motor_calibration.left_reverse_curve` e `motor_calibration.right_reverse_curve` in `profilo_guida.json`. Usa coppie stimate dai rettilinei `[velocità in m/s, PWM in percentuale]` per ciascuna ruota in retromarcia. Il profilo attuale contiene curve sperimentali nei due versi. Prima della rotazione serve il margine di guida più **0,35 m**. La manovra si arresta se lo spostamento supera **0,35 m**, se dura oltre **15 s**, se la bussola smette di indicare una rotazione o se la rotazione osservata è opposta al comando. Restano attivi lo stop operatore, il watchdog, i limiti di velocità, le verifiche di freschezza dei sensori e il geofence. [Scheda trazione e arresto](calibrazione/trazione-sicurezza.md)

## Riaggancio automatico durante la corsa

Il controllore mette a zero la trazione e mantiene aperta la corsa per almeno **2 s**. Per calcolare il raccordo usa la prua della bussola e un FIX più recente di quello all'inizio dell'attesa. La velocità tra FIX, e quella RMC se disponibile, deve essere al massimo **0,10 m/s**. Se la posa ferma non è confermata entro **5 s**, la corsa termina.

Il Rover cerca un ingresso in avanti a partire dall'ultimo avanzamento sul ramo corrente, fino a **8 m** lungo la traccia. Verifica curvatura e margine dal geofence lungo tutto il raccordo. Se trova un ingresso percorribile, riparte con la rampa nella stessa corsa. Se non lo trova, o serve un altro riaggancio prima di ulteriori **3,2 m** di avanzamento, la corsa termina. FIX, correzioni RTCM, bussola, geofence, STOP e presenza dell'operatore restano verificati. Il registro salva la causa, l'attesa e l'esito.

## Come segue la traccia

Da **Parametri di prova** sull'HP puoi cambiare per una corsa look-ahead, guadagno sterzo, soglie laterali, velocità comandata, limiti della rotazione, PWM minimo richiesto e massimo, rampa di accelerazione, margine geofence ed età massima di FIX, RTCM e bussola. Il Rover accetta i set con selezione HP valida, bussola e posa confermata a motori fermi. Il PWM può variare entro il profilo e il minimo richiesto viene raggiunto con la rampa a partire dal gradino di avvio calibrato. La rampa di accelerazione può scendere fino a 5 punti PWM/s. La decelerazione usa il profilo di bordo. Il margine parte dal minimo di bordo e le età dei sensori si possono rendere più restrittive. I controlli FIX, RTCM, bussola, geofence, velocità misurata e STOP sono sempre attivi. La crociera deve essere inferiore al limite comandato. Il fattore velocità si applica ai segmenti con velocità registrata. Il registro conserva il set impiegato, anche quando si riprende la corsa da un punto salvato.

Il tempo di corsa disponibile cresce con la lunghezza della traccia, la lunghezza dell'eventuale raccordo e la velocità di crociera configurata. La validazione ammette anche stime superiori a quattro minuti per la traccia o a sei minuti con raccordo.

Per una traccia con arrivo a meno di 2 m dalla partenza, il controllore web segue l'avanzamento nell'ordine dei campioni. Dichiara la meta raggiunta quando il Rover si avvicina all'arrivo nell'ultimo tratto. In curva può ridurre la velocità di entrambe le ruote per rispettare il profilo PWM misurato.

Durante la riproduzione dall'HP il Rover valuta l'angolo del bersaglio nominale a **3 m** rispetto al muso e interpola il look-ahead richiesto tra questi punti.

| Angolo del bersaglio nominale | Look-ahead richiesto |
| --- | ---: |
| Fino a 20° | 3,0 m |
| 45° | 1,5 m |
| Da 70° | 0,5 m |

La distanza nominale di 3 m mira a individuare prima le curve. Il controllore può poi cercare un altro bersaglio in avanti che mostri già la svolta, mantenendo l'ordine dei campioni. Il valore nel log è quello effettivamente scelto. La soglia di errore laterale è di 1 m sulla traccia e sui raccordi di avvio e ripresa ordinari. Durante il raccordo e la svolta di **Aggancia da qui**, lo scostamento resta disponibile in telemetria. I controlli sul bordo del geofence e sui sensori si applicano anche durante il recupero.

Sulla traccia, la riproduzione web moltiplica per **1,2** la curvatura Pure Pursuit prima di convertirla nelle velocità delle due ruote. Questo aumenta la differenza tra ruota interna ed esterna. Restano applicati il limite di curvatura in marcia avanti, le capacità misurate delle ruote, il limite PWM e la rampa del profilo.

Il controllore aggiorna la prua dalla bussola a ogni ciclo di guida. I FIX RTK continuano a fornire la posizione e a verificare lo spostamento. Se il bersaglio rimane dietro, ferma la riproduzione e riallinea il Rover manualmente e valida di nuovo la posa. Gli arresti compaiono nel journal con prefisso `[REPLAY]`. Dopo il neutro, il Rover restituisce il controllo alla guida manuale. Autopilota segnala un comando rifiutato quando la riproduzione ha ancora la trazione.

La velocità richiesta sulla traccia segue la velocità registrata per segmento, calcolata dalla distanza e dai tempi dei FIX. Se questi dati mancano o sono incoerenti, usa la velocità RMC registrata, se disponibile. Con una velocità registrata valida, accorciare il look-ahead non riduce di per sé la velocità richiesta. Rampa, arresto alla meta, controlli della velocità e capacità delle ruote in curva si applicano sempre. Sui tratti senza dati di velocità usa la crociera di profilo e, in rettilineo, il PWM registrato se disponibile. Se lo spostamento GNSS non raggiunge 20 cm per 1,5 s, aumenta il PWM della ruota più veloce verso almeno il 40%, conservando il rapporto di sterzata. Dopo 3 s senza progresso, se RMC e velocità tra FIX sono entrambe al massimo **0,10 m/s** e lo spostamento è inferiore a **0,10 m**, il recupero prova **50%, 60% e 70% PWM** sul lato più veloce, in sequenza con la rampa attiva. Ogni gradino dura **3 s** finché il Rover resta fermo. Per il tentativo servono la prua allineata, almeno **2 m** dal bersaglio finale del tratto e **2 m** di riserva oltre al margine geofence. Al primo movimento rilevato o quando vengono meno queste condizioni, torna al limite di velocità del comando ordinario. La corsa si ferma se manca progresso dopo l’ultimo gradino. Senza le condizioni per il recupero a gradini si applica lo stop dopo **6 s** senza progresso. Il registro riporta il gradino richiesto e quando viene raggiunto.

In marcia dall'HP il profilo usa soglie distinte per le due stime di velocità. Per RMC e velocità tra FIX si applicano soglie distinte e una conferma di oltre **1 s** su campioni distinti. Leggi i valori nella tabella dei controlli. Il limite di **0,50 m/s** continua a valere per la velocità comandata. Il motivo riportato nella pagina e nel journal include entrambi i valori disponibili e l'ultimo PWM SX/DX.

Il calcolo tra FIX usa l'intervallo UTC dei messaggi GGA, compreso il passaggio a mezzanotte. L'ora di ricezione sul Raspberry resta il riferimento per l'età del dato. Un GGA ripetuto con la stessa ora UTC non rinnova il FIX. Un intervallo non crescente o uno scarto di oltre 1,5 s fra intervallo UTC e intervallo di ricezione interrompe la prova.

In una curva sulla traccia, dopo **3 s** senza uno spostamento GNSS di almeno **20 cm**, il recupero può allargare la curva per dare trazione anche alla ruota interna. Il riferimento per l’interna è la soglia di trazione del profilo, **40% PWM**. L’esterna resta entro il massimo del profilo, **70%**. Si applicano la rampa, il limite di velocità e i controlli GNSS e geofence. Se il Rover resta fermo dopo il recupero, la guida termina e riporta gli ultimi PWM.

Per le curve strette l’operatore ha richiesto una prova con **70% PWM all’esterno e 20% all’interno**. Prima di adottare questi valori, misura la risposta di entrambe le ruote al 70% e verifica velocità e margine di arresto. Per la svolta finale di aggancio si usa una sola ruota motrice.

## Registrazioni di riproduzione

**Registrazione errori automatica** è sempre attiva in Riproduzione. A fine corsa, a STOP e dopo un arresto, la pagina salva un resoconto nel browser. **Scarica registro errori** esporta i tentativi della missione, con motivo finale, ultimi PWM e segnalazioni di recupero. Una disconnessione viene annotata anche se il browser non riceve il resoconto finale. Il registro del browser conserva gli ultimi 30 tentativi complessivi.

Ogni avvio o ripresa scrive un JSONL separato in `/home/terminator/Documents/replay-runs/` nell'installazione standard. Se `ROVER_MISSIONS_DIR` punta a un percorso personalizzato, la cartella predefinita è `replay-runs` accanto a quella delle missioni. Imposta `ROVER_REPLAY_LOG_DIR` nel servizio Rover per usare un percorso scrivibile persistente. Con overlayroot, un log sullo strato temporaneo può sparire al riavvio.

Il file contiene posizione e timestamp FIX, orientamento, bersaglio, look-ahead, errore laterale, curvatura, recupero trazione e PWM SX/DX inviati al driver. La riga finale riporta motivo dello stop, ultimo comando, controlli e numero di campioni scartati. Per i controlli che forniscono una misura, il resoconto include valore rilevato, soglia e unità. Lo scostamento laterale distingue la soglia su traccia (`track_error_m`) da quella sul raccordo (`approach_error_m`). Per una rotazione il resoconto indica quali limiti tra traslazione e durata sono stati superati. L'HP riceve gli stessi controlli per il suo registro errori. Il journal indica il percorso con `[REPLAY] Log corsa`. La scrittura avviene fuori dal ciclo di guida.

## Aggiornare e verificare il Raspberry

Sul Raspberry, a Rover fermo, scarica gli aggiornamenti di `main` già pubblicati. Verifica prima il filesystem con `findmnt -T /home/terminator/Documents -o TARGET,SOURCE,FSTYPE,OPTIONS`. Con `overlayroot` attivo, un aggiornamento scritto nello strato temporaneo può sparire al riavvio.

```bash
cd /home/terminator/Documents &&
git pull --ff-only origin main &&
git log -1 --oneline &&
python3 -B -c 'from modules.follow_route import GNSS_HEADING_MIN_DISPLACEMENT_M, NEARBY_JOIN_SEARCH_RADIUS_M; from modules.web_replay import PROTOCOL, WEB_ENTRY_RADIUS_M, WEB_REPLAY_HOLD_TIMEOUT_S; print(PROTOCOL, WEB_ENTRY_RADIUS_M, WEB_REPLAY_HOLD_TIMEOUT_S, GNSS_HEADING_MIN_DISPLACEMENT_M, NEARBY_JOIN_SEARCH_RADIUS_M)' &&
sudo systemctl start terminator-rover.socket &&
sudo systemctl restart terminator-rover.service &&
curl -fsS --max-time 10 http://127.0.0.1:8080/healthz
```

Il controllo del modulo stampa `terminator-replay-v3 5.0 2.0 0.1 20.0` con i valori di questa versione. Se compare `ModuleNotFoundError`, verifica che `git remote -v` mostri il repository Rover e che il checkout contenga `modules/web_replay.py`. La risposta `{"status": "ready"}` conferma che il servizio risponde. Aggiorna anche il checkout HP e ricostruisci l'Hub.

## Storico nelle pagine locali del Rover e del PC

Per una nuova traccia, dalla pagina **Autopilota** assegnare un nome alla missione, premere **REC FILARE** e guidare manualmente. A fine passaggio premere **STOP**, poi **SALVA TRACCIA**. Verificare il nome e il numero di punti nella conferma del salvataggio. Per misurare la deriva usare un tratto in avanti e conservare una missione per ogni configurazione di trim.

La sezione **Storico delle tracce** mostra le missioni della cartella `missions/` del Rover con data, numero di punti e presenza di campioni motore. Selezionando una missione, il server ne invia il JSON completo in sola lettura. La pagina disegna la forma della traccia, mostra qualità GNSS, lunghezza indicativa, tabella dei punti e JSON originale; **Scarica copia JSON** salva una copia sul PC. La lettura dello storico e la visualizzazione non avviano i motori.

Le prove del 23 novembre e le registrazioni usate per calibrare il trim sono descritte nel [resoconto di calibrazione](calibrazione-motori-e-tracce.md#prove-manuali-del-23-novembre-2026). I vecchi JSON rimossi dal catalogo HP si trovano nello storico privato del volume `mapdata`. Per recuperare una nuova traccia usare il nome restituito dalla conferma di salvataggio.

Sul PC usare **Tracce dal PC** per selezionare uno o più JSON, oppure **Scegli una cartella del PC** per selezionare la cartella `missions`: la pagina aggiunge i JSON trovati in **Registrazioni disponibili**. I file restano locali durante la visualizzazione. Al clic su **Valida la traccia selezionata e mostra anteprima live**, il JSON viene inviato in memoria al Rover per l'anteprima.

La pagina funziona anche aperta come `file:///.../static/riproduzione.html`: in questo caso occorre indicare l'indirizzo del Rover, per esempio `http://terminator.local:8080` oppure il suo IP. La comunicazione con il Rover usa il WebSocket `/ws`. Il geofence salvato nella Mappa Live è condiviso automaticamente solo se Mappa e Riproduzione sono aperte nello stesso browser **e nella stessa origine**; `file:///` e `http://terminator.local:8080` non condividono l'archivio del browser. Per usare la selezione della Mappa, aprire entrambe le pagine dall'indirizzo del Rover. In alternativa, la pagina locale permette di importare il GeoJSON del geofence dal PC per la sola anteprima.

## Disegnare e salvare il geofence

Nella sezione 2 di Riproduzione si può disegnare un singolo poligono sulla mappa satellitare, modificare i vertici, rimuoverlo, importare un `.geojson`/`.json` o tornare al poligono selezionato in Mappa Live. La traccia selezionata è sovrapposta alla mappa. Se non si dispone di un file, basta disegnare il poligono; i file esportati dalla pagina Rilievo e quelli già salvati in `Geofencing` sono importabili.

La cartella del progetto `Geofencing/` è stata creata. **Salva sul PC in Geofencing** usa il selettore di cartella del browser: scegliere `boyz-terminator-main` oppure `Geofencing`; il file viene scritto nella sottocartella `Geofencing`. Nei browser senza accesso diretto alle cartelle, la pagina scarica il GeoJSON e indica di spostarlo manualmente in `Geofencing`. **Salva sul Rover in Geofencing** invia il poligono al server, che lo valida e salva in `/home/terminator/Documents/Geofencing/`; l'elenco permette poi di riaprirlo. Questa configurazione resta un'anteprima: il file salvato non abilita il movimento automatico.

`modules/route_replay.py` verifica che la missione abbia almeno due posizioni distinte, punti RTK FIX, timestamp crescenti quando presenti, nessun salto maggiore di 5 m fra campioni e un percorso interamente dentro un singolo poligono GeoJSON con margine iniziale di 0,75 m dal bordo. Il margine è riferito alla posizione del ricevitore/centro, non all'ingombro completo del rover. La geometria del poligono va ancora verificata sul campo; non basta il dato salvato nel browser per autorizzare il movimento.

Il loop del server aggiorna l'anteprima a 5 Hz. Rifiuta posizione senza FIX o più vecchia di 1,5 s, correzioni RTCM disconnesse o più vecchie di 4 s, posizione fuori geofence, errore laterale oltre 0,8 m, meta entro 0,5 m e bersaglio dietro al Rover. L'anteprima usa la prua del WT9011DCL anche da fermo. Se la bussola scade o manca la calibrazione, mostra il motivo del blocco. L'inizializzazione dello yaw descritta sotto appartiene al controllore da terminale.

`MotorCalibration` trasforma velocità richieste e curvatura in percentuali SX/DX usando due curve e una rampa. Il controllore da terminale carica i valori sperimentali di `profilo_guida.json` e rifiuta velocità oltre gli intervalli misurati. Le misure e il metodo sono nella [guida di calibrazione](calibrazione-motori-e-tracce.md#misure-con-le-ruote-riparate).

<a name="stato-del-collaudo-sul-rover"></a>

## Prove precedenti da terminale

1. **Trazione e arresto.** L'operatore ha riparato le ruote e ha riferito tre prove del pulsante d'arresto fisico. Le registrazioni in avanti dopo la riparazione forniscono un primo profilo PWM.
2. **Geofence.** La missione scelta è stata validata con `GeofenceTOTALEprove.geojson`. Il controllore legge il file a bordo. Il margine di 2 m del profilo sperimentale va verificato rispetto all'ingombro del Rover e alla distanza di arresto sul fondo di prova.
3. **Esito reale noto.** Il Raspberry ha caricato la missione, ricevuto FIX, RTCM e IMU e restituito `STOP: Posiziona il rover entro 0,5 m dalla partenza`. Il log disponibile in chat documenta l'arresto preliminare.
4. **Da verificare in campo.** Completamento di raccordo e andata, errore laterale e distanza di arresto misurati, comportamento alla perdita di posa o controllo. Il monitor ostacoli a bordo non è integrato. Il collaudo da terminale è supervisionato, in area libera e con apparato di taglio scollegato.

I limiti numerici dell'anteprima sono valori iniziali conservativi per individuare dati incoerenti: non sono ancora soglie validate per questo telaio o questo vigneto.

L'operatore ha indicato un prato libero di circa un ettaro per il collaudo, con
funghi di stacco batteria, E-STOP fisici e virtuali e watchdog. La disponibilità
dell'area di prova è acquisita. Il risultato del collaudo fisico della versione
aggiornata resta da registrare.

Il raccordo con una posa di riferimento valida non ha un raggio massimo di
partenza prefissato. Il controllore verifica la percorribilità secondo geofence,
curvatura e tempo disponibile. La partenza con allineamento manuale resta una
modalità distinta per quando il Rover è già in testa alla traccia.

Per una registrazione FIX con tratti rettilinei in marcia indietro usare
`--reference-includes-reverse` insieme a `--approach-reference`. Il calcolo
converte la direzione dello spostamento all'indietro nella direzione del muso
prima di confrontarla con lo yaw IMU.

Nel controllore da terminale, `--straight-approach` usa un raccordo rettilineo
con `--approach-reference`. L'operatore allinea il Rover alla retta verso il
primo punto e alla direzione iniziale della traccia, con una tolleranza di 45°.
`--entry-radius` accetta 0,1, 0,2, 0,5 o 3 m. Il raggio si applica alla
transizione dal raccordo alla traccia. Il raccordo rettilineo da terminale usa
3 m come valore predefinito.

## Prima prova di Pure Pursuit

Webots, l'anteprima del Rover e il controllore da terminale condividono `modules/pure_pursuit.py`, che calcola il punto da inseguire e la curvatura. Il controllore legge `GeofenceTOTALEprove.geojson`, interpola il profilo PWM e passa i comandi a `MotorDriver`. Il nome predefinito del comando punta a una traccia di prova archiviata. Per la prova attuale indicare esplicitamente `MappaComandoGiusta_1795443596.json` dal punto 1 al **46**, il più lontano dalla partenza, per **33,80 m**. L'andata viene percorsa in avanti. La corsa termina al punto 46.

Nel modello con driver simulato l'andata di 33,80 m è terminata in circa 127 s. Partendo dalla posa finale della registrazione `50trattino50_1795449400.json`, il pianificatore ha trovato un raccordo di 21,9 m. Nello stesso modello, raccordo e andata sono terminati in circa 209 s, con errore laterale massimo di circa 0,28 m e comandi finali SX/DX a zero. Questi numeri sono risultati di simulazione.

Per la partenza manuale l'operatore allinea il Rover al primo tratto. Il controllore usa la direzione iniziale della traccia e aggiorna lo yaw dalle variazioni IMU. Il raccordo invece stima lo yaw iniziale dalla registrazione di riferimento e confronta la direzione stimata con lo spostamento GNSS durante l'avvicinamento.

Il monitor ostacoli a bordo è attualmente indisponibile. Il controllore da terminale è destinato al collaudo con presenza continua dell'operatore e arresto fisico indipendente funzionante. Il programma da terminale termina e porta i comandi a zero quando l'operatore rilascia Spazio, preme Q o quando un controllo fallisce. Un blocco del processo Python richiede l'intervento dell'arresto fisico.

### Controllore locale sul Raspberry

`python3 -m modules.follow_route` valida traccia e geofence dalla radice del progetto senza inizializzare l'hardware. Per l'esecuzione supervisionata il parametro `--profile` richiede un JSON locale con i valori misurati di `imu_yaw_sign`, `cruise_mps`, `max_speed_mps`, `clearance_m` e `motor_calibration` (`track_width_m`, `left_curve`, `right_curve`, `max_pct`, `ramp_pct_per_s`). Le curve SX e DX contengono coppie `[m/s, percentuale PWM]` a partire da `[0, 0]`. Il limite è 70% per lato. Il profilo richiede inoltre le conferme `wheels_verified` e `physical_estop_verified`. Non usare le misure ottenute con i copertoni che slittano sul cerchione.

Pubblicare da Lenovo su `main` e aggiornare il Raspberry con `git pull --ff-only origin main` nella cartella di lavoro del servizio. Per il collaudo da terminale servono `profilo_guida.json` nella radice, la missione e un riferimento della sessione corrente in `missions/`, e il geofence in `Geofencing/`.

Per validare i file senza inizializzare l'hardware, dal terminale del Raspberry eseguire:

```bash
cd /home/terminator/Documents
python3 -m modules.follow_route --mission MappaComandoGiusta_1795443596.json --until-sample 46
```

Prima del collaudo fermare il server di teleoperazione per liberare GPS, IMU e GPIO. Prima di eseguire l'esempio, impostare `riferimento` al nome esatto del JSON della sessione corrente. Con il Rover sorvegliato e l'area libera, nello stesso terminale eseguire:

```bash
cd /home/terminator/Documents
BASE_TAILSCALE_HOST=100.85.248.82 BASE_RTCM_PORT=5000 \
python3 -m modules.follow_route \
  --mission MappaComandoGiusta_1795443596.json \
  --until-sample 46 \
  --approach-reference "$riferimento" \
  --straight-approach --entry-radius 3 \
  --profile profilo_guida.json \
  --log "replay-raccordo-$(date +%Y%m%d-%H%M%S).jsonl"
```

Dopo **GNSS FIX**, **RTCM connesso** e **IMU attiva**, tenere premuto **Spazio**. La corsa termina premendo **Q**, rilasciando Spazio per più di circa 0,8 s, alla meta o su un controllo fallito. Per ogni corsa usare un nuovo file `--log`. Il JSONL registra la fase (`raccordo` o `traccia`), curvatura, distanze, comandi SX/DX e motivo dell'arresto.

`--approach-reference` richiede una registrazione in avanti a comando stabile e una posa finale ferma con FIX. Usare una registrazione della sessione corrente, con il Rover ancora nella posa finale. Il programma richiede accordo entro **0,5 m** e **8°** con quella posa e un raccordo compatibile con il geofence e la curvatura ammessa. Se mostra **Posa attuale diversa dalla fine della registrazione di riferimento**, acquisire un riferimento valido per la posa attuale oppure riportare il Rover a mano alla partenza e avviare la missione allineata senza `--approach-reference`.
