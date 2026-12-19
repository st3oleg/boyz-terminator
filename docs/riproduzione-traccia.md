# Riproduzione traccia

**Aggiornato il 9 dicembre 2026.** Il 2 dicembre, nel pomeriggio, l'operatore ha riportato il primo giro ad anello chiuso all'incirca con la riproduzione dall'HP. Il registro del Codice 0 conserva l'esito, i push e le modifiche successive da collaudare. [Codice 0 di inizio dicembre](codice-0-inizio-dicembre.md)

## Prova dalla pagina Riproduzione dell'HP

La prua usata per sterzare proviene dal WT9011DCL in modalità 9 assi, corretta per il montaggio e il nord vero. Prima della prima prova esegui [installazione, calibrazione e collaudo a bordo](witmotion-wt9011dcl-raspberry.md#5-installare-il-lettore-usato-dal-servizio-rover).

Con HP e Rover aggiornati, scegli la missione e il geofence in **Gestione**. L'Hub verifica la geometria e invia la coppia approvata al Rover usando il token del dispositivo. Per quella riproduzione il Rover usa il perimetro approvato e il margine del profilo locale `profilo_guida.json`. Prima della prova verifica il margine di arresto sul campo, scollega l'apparato di taglio e tieni accessibile l'arresto fisico. Il monitor ostacoli a bordo resta indisponibile.

1. Dalla Mappa Live apri **Gestione**. Scegli una missione dall'archivio HP e un geofence salvato. Per modificare la traccia, usa **Modifica traccia** e conferma con **Salva copia**. Premi **Valida e vai a Riproduzione**. La plancia mostra il geofence approvato e verifica ancora posa, raccordo e margine sul Rover. Per cambiare perimetro, ferma la corsa e torna in **Gestione**. Se il Rover viene riavviato o la selezione scade, conferma di nuovo la coppia in **Gestione**. [Pagina Gestione](https://stefano-hp-notebook.taildc6798.ts.net/gestione.html)
2. Premi **Collega Rover** e allinea il Rover verso l'inizio della missione. Un tocco su **WASD** o sui pulsanti imposta il gradino, che resta impostato al rilascio. I motori aspettano 0,15 s di stabilità della richiesta, poi raggiungono il gradino con una rampa di 0,5 s. Fermati con **Spazio** o **STOP manuale**. La validazione acquisisce due nuovi FIX RTK a motori fermi e verifica che la prua della bussola calibrata sia recente.
3. La tolleranza di ingresso nella traccia è di 5 m. Il raccordo può iniziare più lontano.
4. Con il Rover ancora fermo, premi **Valida con la posizione attuale del Rover**. Il raccordo valido compare tratteggiato in arancione. Le spunte indicano l'esito di posizione e orientamento. Il pannello **Riproduzione supervisionata** mostra collegamento, traccia, geofence, profilo, RTK, RTCM, bussola e raccordo. In caso di blocco, leggi il controllo in rosso o il motivo sotto il pulsante.
5. Premi **Avvia riproduzione** una volta. Premi **STOP** oppure **Esc** per terminare. La corsa prosegue con la scheda in secondo piano finché il browser risponde al Rover. Se chiudi la pagina o il collegamento si interrompe, la riproduzione si ferma. Il browser mostra un avviso se rileva un'interruzione prolungata di 2 s. L'arresto a bordo segue i propri tempi di controllo.

La **Vista di guida** mostra il Rover, la traccia vicina in azzurro e una freccia gialla che segue la curvatura comandata verso il bersaglio Pure Pursuit. Usa il modello del telaio di Webots semplificato. A fine corsa conserva l'ultimo fotogramma e mostra il motivo dell'arresto.

## Controlli di arresto dalla pagina HP

Le soglie descrivono la guida supervisionata dall'HP e il profilo Rover salvato nel repository. L'anteprima locale e il controllore da terminale hanno regole proprie. La validazione blocca l'avvio prima di inviare comandi di trazione. In marcia la pagina mostra subito un avviso per le condizioni transitorie. Una lettura oltre la soglia di rallentamento riduce il comando. Un sensore indispensabile indisponibile o una violazione di sicurezza osservata portano subito i comandi a zero. La perdita del FIX segue la finestra di ripresa descritta in tabella. Per gli altri controlli che prevedono una conferma, il Rover termina la corsa se la condizione dura oltre **1 s** e riprende dalla rampa se i dati tornano validi. Per una velocità eccessiva servono anche almeno **due campioni distinti** oltre soglia della stessa fonte. Anche per errore laterale, geofence e incoerenza della prua il blocco definitivo richiede conferma da un nuovo FIX. I comandi di arresto, la perdita di supervisione e la validazione iniziale seguono i rispettivi controlli.

L'aggiornamento del 5 dicembre aggiunge nuove soglie di velocità, conferma temporale e un limite laterale di **1 m** sulla traccia. Durante **Aggancia da qui** misura lo scostamento nel raccordo e nella svolta. Il precedente commit Rover `7abcb4f` fermava il raccordo se lo scostamento supera **1 m**. La svolta finale nello stesso commit usa la soglia della traccia di **3 m**.

| Fase | Controllo | Parametri e condizione | Effetto |
| --- | --- | --- | --- |
| Validazione | Missione | **2–10.000 punti** in ingresso e almeno **2 posizioni distinte**. Coordinate valide, punti registrati con **RTK FIX**, timestamp presenti in ordine crescente, salto massimo **5 m** tra punti. I waypoint dell'editor usano il formato `edited` e sono senza dati di acquisizione. | Rifiuta una traccia con geometria o dati non validi. |
| Validazione e guida | Geofence e margine | Polygon GeoJSON semplice e senza fori approvato dall'Hub. Traccia, raccordo e posizione rispettano il margine del perimetro approvato. Margine minimo accettato **0,75 m**, margine del profilo **1 m**. La traccia è verificata con campioni distanti al massimo **0,25 m**. Il raccordo rettilineo verifica tutto il segmento con una riserva pari a metà dell'intervallo tra campioni. | Rifiuta la geometria fuori margine. In guida ferma il Rover se la posizione esce dal perimetro o si avvicina al bordo oltre il margine. |
| Validazione | Profilo motori | Profilo leggibile, ruote e arresto fisico confermati, curve PWM–velocità valide per entrambi i lati. Crociera **0,27 m/s**, limite ordinario **0,50 m/s** e limite separato **0,90 m/s** sui rettilinei idonei della riproduzione web, PWM **40–70% per lato attivo**, rampa **20 punti PWM/s** sopra la soglia di trazione (minimo ammesso **5 punti/s**), carreggiata impostata **0,68 m**. Le soglie di rallentamento devono essere positive e inferiori al rispettivo limite. | Rifiuta un profilo non valido e vincola velocità, PWM e rampa di guida. |
| Validazione e avvio | Trazione disponibile | Motori a zero, driver disponibile, trazione reale abilitata, registrazione e comandi di trazione interrotti. | Attende o rifiuta la preparazione. Una corsa già attiva mantiene il controllo fino al rilascio. |
| Validazione e avvio | Posa ferma | Entro **5 s** servono **2 nuovi FIX** a motori a zero e distanti al massimo **0,15 m**. La posa al momento dell'avvio può differire al massimo **0,50 m**. Il riferimento ha una validità massima di **120 s**. | Blocca l'avvio e richiede una nuova validazione se la posa non è confermata, si sposta o scade. |
| Validazione | Misura GNSS manuale di compatibilità | Solo nel flusso precedente. Misura di **10 s**, almeno **5 campioni FIX**, percorso di almeno **1 m**, scostamento dalla retta al massimo **0,15 m**, confronto con la bussola entro **15°** se previsto. | Rifiuta il riferimento manuale incoerente. Nel flusso attuale la posa si conferma a Rover fermo. |
| Avvio ordinario | Ingresso dalla partenza | Tolleranza di ingresso **5 m**. Oltre quella distanza, verifica del raccordo verso il primo punto. Scarto angolare massimo **45°** tra raccordo e direzione richiesta, sia alla partenza sia all'ingresso quando applicabile. | Blocca la partenza se non trova un ingresso percorribile in avanti. |
| Ripresa | Punto salvato e compatibilità della posa | Punto recuperabile dopo la disconnessione per **10 min**. Posa ferma entro **0,30 m** di lato e fra **−0,20 e +2,00 m** lungo la prua del punto salvato. Ricerca un ingresso distante almeno **1 m** dalla posa, nei successivi **3,2 m** lungo la traccia. Tolleranza d'ingresso **0,50 m**, allineamento massimo **45°** quando richiesto. | Blocca la ripresa se manca un punto salvato o la nuova posa è incompatibile. Per scegliere un altro ingresso si usa **Aggancia da qui**. |
| Aggancio | Punto vicino e raggiungibile | Proietta la posa sul ramo più vicino e prova ingressi ogni **0,50 m** fino a **8 m** di avanzamento lungo la traccia. Negli anelli chiusi attraversa anche la giunzione. Sceglie il raccordo più breve fra quelli verificati, fino a **10 m** di lunghezza, con raggio minimo di circa **1 m**. A parità di lunghezza preferisce l’ingresso più vicino alla tangente. Il Rover verifica tutto il raccordo e la possibilità di proseguire in avanti sulla traccia. | Rifiuta l'aggancio se nessun punto utile o raccordo rispetta queste condizioni. |
| Validazione e guida | RTK FIX | Stato **FIX** e campione con età fra **0 e 1,5 s**. | Blocca la validazione se il FIX manca, è obsoleto o la posizione è invalida. Durante la corsa, se il FIX manca o scade, azzera subito i comandi motore per almeno **5 s**. Può riprendere la stessa corsa con la rampa entro **60 s** dall'inizio della sosta, dopo che due nuovi FIX confermano la posa ferma (velocità tra FIX e RMC, se disponibile, al massimo **0,10 m/s**) e se i controlli di guida e la presenza operatore lo consentono. Alla scadenza termina la corsa. |
| Validazione e guida | Correzioni RTCM | Collegamento attivo e ultima correzione fra **0 e 4 s**. | Blocca o arresta se manca il collegamento o il dato è scaduto. |
| Validazione e guida | Bussola WT9011DCL | Prua calibrata valida, età fra **0 e 0,5 s**. | Blocca o arresta se la prua manca, è scaduta o la calibrazione è indisponibile. |
| Guida in avanti | Coerenza tra prua e spostamento | Con la bussola, il confronto usa uno spostamento tra FIX di almeno **0,25 m**. Uno scarto di **90° o più** tra spostamento misurato e prua segnala moto incompatibile. Con RMC di almeno **0,50 m/s** e corso recente (**1,5 s**), si controlla anche uno scarto superiore a **45°** quando lo conferma la direzione misurata tra FIX recenti. | Arresta se GNSS e bussola non concordano. Durante una rotazione la prua segue i controlli della manovra. |
| Guida | Orologio e intervallo fra FIX | Timestamp di ricezione e intervallo GNSS utilizzato devono crescere. L'ora UTC GGA, quando fornita, deve essere valida e lo scarto tra intervalli di ricezione e GNSS deve restare entro **1,5 s**. | Arresta se l'intervallo è incoerente, evitando di basare la velocità su tempi non validi. |
| Guida | Velocità calcolata fra FIX | Distanza tra due FIX divisa per l'intervallo. Rallentamento oltre **1,20 m/s** e soglia di stop **1,50 m/s**. | Mostra un avviso, riduce il comando e mette a zero oltre soglia in attesa di conferma. Il messaggio mostra anche RMC, ultimo PWM e durata dell'intervallo. |
| Guida | Velocità GNSS RMC | Lettura usata entro **1,5 s**. Rallentamento oltre **1,50 m/s** e soglia di stop **2,00 m/s**. Una velocità negativa attiva il neutro cautelativo. | Applica un secondo limite indipendente. Se entrambi richiedono un rallentamento, prevale il comando più restrittivo. |
| Raccordo e traccia | Errore laterale | Soglie configurabili fino a **1 m** nei raccordi e sulla traccia. | Mette a zero quando supera la soglia attiva. Dopo più di **1 s** e un nuovo FIX che conferma l'errore durante la percorrenza della traccia, avvia il riaggancio automatico. |
| Guida | Bersaglio | Look-ahead da **0,50 a 3,00 m** sulla traccia, con **1,00 m** come valore predefinito e sul raccordo. In prossimità della fine del tratto il bersaglio è l’ultimo punto disponibile. | Se la rotazione non è disponibile, blocca la marcia verso un bersaglio dietro al Rover. |
| Ingresso con bussola | Arresto e allineamento | Distanza dal punto d’ingresso entro la più restrittiva fra **0,50 m** e la tolleranza laterale su traccia. Errore rispetto alla tangente entro **20°**. A motori a zero serve un nuovo FIX e velocità tra FIX, e RMC se disponibile, al massimo **0,10 m/s**. | Con prua fuori tolleranza ruota sul posto e ricontrolla la posa ferma prima della marcia. Se il punto è stato superato, tenta un nuovo raccordo in avanti dalla posa ferma. |
| Rotazione sul posto | Geometria e profilo | Per le ruote in versi opposti servono entrambe le curve di retromarcia. In guida web, quando disponibile, inizia da **45°** di errore e finisce entro **20°**. Traslazione massima configurabile fino a **0,75 m** e riserva di **0,75 m** oltre al margine geofence. | Impedisce una rotazione senza profilo o senza spazio. Se il telaio supera il limite di traslazione, interrompe la manovra. |
| Rotazione | Coerenza e progresso | Parte da **40% PWM** su ogni ruota attiva. Dopo **3 s** senza un avanzamento di **5°** nel verso richiesto, prova il gradino successivo fino al tetto del profilo. Ogni avanzamento confermato azzera il timer di mancato progresso. | Ferma dopo **15 s senza progresso** per impostazione predefinita. Il verso della rotazione è fissato all'avvio. Se la prua torna nel verso opposto oltre la soglia di **5°**, oppure supera il bersaglio fuori tolleranza, il Rover comanda l'arresto. |
| Guida | Trazione senza avanzamento | Progresso atteso **0,20 m**. Dopo **1,5 s** senza progresso applica recupero con riferimento **40%**. Dopo **3 s** può tentare i gradini **50%, 60%, 70%** da fermo, con la rampa attiva e **3 s** per ciascun gradino. Sulla traccia può allargare la curva con riferimento **40%** alla ruota interna. Se i gradini non sono disponibili, arresta dopo **6 s** senza progresso. | Il Rover usa RMC e FIX freschi per confermare che sia fermo prima di aumentare il PWM oltre il limite ricavato dalla curva di marcia. Mantiene i controlli sulla velocità misurata e torna al comando normale appena rileva movimento. Se il Rover resta fermo, arresta la trazione. |
| Avvio e guida | Presenza, collegamento e ciclo | Risposte valide entro **1,5 s**. Scadenza oltre **4 s** dall'invio dell'ultima richiesta con risposta valida. Timeout di invio **0,25 s**. Ciclo nominale **0,2 s**, ritardo massimo **1 s**, incremento di rampa calcolato su un massimo di **0,5 s**. | Arresta su perdita di supervisione, chiusura del WebSocket, errore di invio o ritardo del controllore. |
| Guida | Arresto richiesto o guasto | **STOP**, **Esc**, **Spazio** per la pausa, passaggio alla teleoperazione, attivazione del dry-run, servizio in arresto, guasto del driver o errore interno. | Comanda il neutro e rilascia la trazione. La pausa può conservare il punto di ripresa. |
| Traccia aperta | Arrivo o durata | Meta entro **0,50 m** e, quando disponibile, residuo entro **0,50 m**. Durata base pari al maggiore fra **120 s** e **30 s + 1,25 × lunghezza / crociera**. L'eventuale raccordo aggiunge **20 s + 1,25 × lunghezza raccordo / crociera**. L’ingresso con bussola aggiunge una riserva pari al limite di mancato progresso in rotazione e **10 s** per le conferme da fermo. | Arresta a destinazione o allo scadere del tempo massimo della missione. |
| Anello chiuso | Ripetizione continua | Partenza e arrivo coincidono. Durante la marcia il bersaglio prosegue oltre la giunzione e i metri rimanenti si riferiscono al giro corrente. | Dopo l’avvio ripete i giri fino a STOP, pausa o arresto di sicurezza. Restano attivi la supervisione e i controlli di sensori, velocità e geofence. |


Nella prova **GIRO**, con il profilo precedentemente in uso, il blocco velocità tra FIX ha confrontato **0,627 m/s** con il limite di **0,500 m/s**, su un intervallo di **1,000 s**. Il valore **RMC 0,942 m/s** era sotto la propria soglia di stop di **2,00 m/s**. I **50/38%** sono gli ultimi PWM comandati. Per capire se il mezzo abbia accelerato o se ci sia stato un salto del FIX, confronta i campioni della corsa e la riga finale `stop` del JSONL.

Durante la riproduzione automatica dall'HP, ogni richiesta di presenza accetta una risposta entro **1,5 s**. La scadenza complessiva è **4 s** dall'invio dell'ultima richiesta confermata. Una richiesta scaduta mette la trazione a zero e apre una finestra di recupero del collegamento di **15 s**. Se torna una conferma valida mentre il Rover è in FLOAT, si chiude il timer del collegamento e prosegue il recupero RTK fino alla scadenza originale dei **60 s**. Il Rover resta fermo fino al ritorno del FIX e alla conferma della posa. Se la connessione si chiude, la pagina Riproduzione tenta di riaprirla e il Rover verifica il punto di ripresa della stessa corsa. Per il recupero automatico lascia aperta la pagina, anche in secondo piano. L'avviso compare dopo **2 s** senza segnali di supervisione. I valori per modalità e i messaggi Alert e WARNING sono nella [tabella delle schede web](README_parametri-schede-web.md).

In caso di perdita della supervisione, il journal del Rover e il resoconto inviato alla pagina riportano le soglie e le ultime **12 richieste**. Per ciascuna richiesta, la diagnostica riporta l'età all'arresto, l'eventuale tempo di risposta e l'esito. Una risposta può essere valida, tardiva o arrivare dopo l'invio di una nuova richiesta. Il journal include anche gli errori di invio e i casi in cui il WebSocket si chiude prima che la pagina riceva il resoconto. Quando il browser trasmette i dati, la diagnostica riporta anche se la scheda era visibile, l'intervallo tra le richieste ricevute dal worker, il tempo di preparazione della risposta e i byte in attesa di invio.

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
2. Seleziona missione e perimetro in Gestione. All’apertura di Riproduzione il Rover conferma la posa a motori fermi e cerca un ingresso in avanti vicino alla posizione attuale. Puoi ripetere la ricerca con **Aggancia da qui**. La mappa mostra il raccordo verificato. Il Rover rallenta vicino all’ingresso, ferma le ruote, verifica la posa e ruota sul posto se la prua è fuori tolleranza. Se il raccordo non è percorribile dalla posa attuale, la validazione blocca l’avvio. Il pulsante **Valida con la posizione attuale del Rover** resta disponibile per preparare l’ingresso dalla partenza.
3. Controlla il metro di aggancio mostrato nella plancia e l'eventuale raccordo sulla mappa. Premi **Avvia riproduzione** per percorrere solo la parte della traccia successiva all'aggancio. La validazione lascia i motori a zero.
4. Se non c’è un raccordo percorribile entro 10 m, avvicina il Rover al ramo desiderato. Se direzione o geofence impediscono il raccordo o la svolta finale, cambia posizione o allineamento e valida di nuovo.

A un incrocio più rami possono essere vicini. Controlla sulla mappa quale tratto è stato scelto prima di avviare.

La svolta all’ingresso richiede le curve motore in retromarcia e **0,75 m** di riserva oltre il margine di guida. Dopo la svolta il Rover ricontrolla la posizione con un nuovo FIX a ruote ferme. Se è fuori dalla zona d’ingresso, può cercare un altro raccordo in avanti dalla nuova posa. Se anche il secondo ingresso fallisce, la corsa termina.

## Rotazione sul posto

La bussola WT9011DCL fornisce la prua attuale del Rover. Il bersaglio scelto su traccia o raccordo può trovarsi anche a **180°**. Il Rover valida il raccordo e il margine dal geofence, ruota sul posto se l'errore verso il bersaglio raggiunge **45°** e riprende la guida quando l'errore angolare scende entro **20°**. Vicino all'inizio proietta la posa solo sui primi **5 m** del percorso per scegliere un punto utile in ordine di traccia.

La rotazione richiede `motor_calibration.left_reverse_curve` e `motor_calibration.right_reverse_curve` in `profilo_guida.json`. Usa coppie stimate dai rettilinei `[velocità in m/s, PWM in percentuale]` per ciascuna ruota in retromarcia. Il profilo attuale contiene curve sperimentali nei due versi. Prima della rotazione serve il margine di guida più **0,75 m**.

Il limite **Rotazione senza progresso (s)** è **15 s** per impostazione predefinita. Il conteggio parte all'avvio della rotazione e riparte a ogni avanzamento di almeno **5°** nel verso richiesto. Salire di PWM non azzera il conteggio. Sul gradino massimo il Rover attende fino alla scadenza del timer se continua a mancare progresso. La rotazione stessa può durare più di 15 s quando la prua continua a progredire.

Lo spostamento resta limitato a **0,75 m** per impostazione predefinita. Il Rover comanda l'arresto se la bussola rileva un arretramento di **5°** dal punto di massima rotazione o se oltrepassa il bersaglio fuori tolleranza. Restano attivi lo stop operatore, il watchdog, i limiti di velocità, le verifiche di freschezza dei sensori e il geofence. [Scheda trazione e arresto](calibrazione/trazione-sicurezza.md)

## Riaggancio automatico durante la corsa

Il controllore mette a zero la trazione e mantiene aperta la corsa per almeno **2 s**. Per calcolare il raccordo usa la prua della bussola e un FIX più recente di quello all'inizio dell'attesa. La velocità tra FIX, e quella RMC se disponibile, deve essere al massimo **0,10 m/s**. Se la posa ferma non è confermata entro **5 s**, la corsa termina.

Il Rover cerca un ingresso in avanti a partire dall'ultimo avanzamento sul ramo corrente, fino a **8 m** lungo la traccia. Verifica curvatura e margine dal geofence lungo tutto il raccordo. Se trova un ingresso percorribile, riparte con la rampa nella stessa corsa. Se non lo trova, o serve un altro riaggancio prima di ulteriori **3,2 m** di avanzamento, la corsa termina. FIX, correzioni RTCM, bussola, geofence, STOP e presenza dell'operatore restano verificati. Il registro salva la causa, l'attesa e l'esito.

## Come segue la traccia

Da **Parametri di prova** sull'HP puoi cambiare per una corsa guadagno sterzo, soglie laterali, velocità comandata, limiti della rotazione, PWM minimo richiesto e massimo, rampa di accelerazione, margine geofence ed età massima di FIX, RTCM e bussola. Il Rover accetta i set con selezione HP valida, bussola e posa confermata a motori fermi. Il PWM può variare entro il profilo e il minimo richiesto viene raggiunto con la rampa a partire dal gradino di avvio calibrato. La rampa di accelerazione può scendere fino a 5 punti PWM/s. La decelerazione usa il profilo di bordo. Il margine parte dal minimo di bordo e le età dei sensori si possono rendere più restrittive. I controlli FIX, RTCM, bussola, geofence, velocità misurata e STOP sono sempre attivi. La crociera deve essere inferiore al limite comandato. Il fattore velocità si applica ai segmenti con velocità registrata. Il registro conserva il set impiegato, anche quando si riprende la corsa da un punto salvato.

Il tempo di corsa disponibile cresce con la lunghezza della traccia, la lunghezza dell'eventuale raccordo e la velocità di crociera configurata. La validazione ammette anche stime superiori a quattro minuti per la traccia o a sei minuti con raccordo.

Per una traccia con arrivo a meno di 2 m dalla partenza, il controllore web segue l'avanzamento nell'ordine dei campioni. Dichiara la meta raggiunta quando il Rover si avvicina all'arrivo nell'ultimo tratto. In curva può ridurre la velocità di entrambe le ruote per rispettare il profilo PWM misurato.

Durante la riproduzione dall'HP, la voce **Look-ahead** dei **Parametri di prova** regola la distanza sulla traccia tra **0,50 e 3,00 m**, con **1,00 m** come valore predefinito. Il Rover interpola cinque punti distanziati di **0,15 m** attorno al look-ahead con pesi **1–2–3–2–1**. Sull'anello la finestra attraversa il punto zero. Su una traccia aperta si restringe presso la meta. Se il bersaglio medio è oltre il margine del geofence, il Rover usa il punto centrale della traccia.

Nei set precedenti usa il valore nominale `lookahead_m`. Sul raccordo il look-ahead resta **1,00 m** e la rotazione all’ingresso segue la tangente del ramo scelto. I controlli sul bordo del geofence e sui sensori si applicano anche durante il recupero.

Sulla traccia, la riproduzione web moltiplica la curvatura Pure Pursuit per il **guadagno sterzo** prima di convertirla nelle velocità delle due ruote. Il valore predefinito è **10×** e la tabella accetta valori da **0× a 100×**. A **0×** il controllore azzera la correzione Pure Pursuit. Con guadagni elevati si raggiunge prima il limite di curvatura in marcia avanti. Restano applicati quel limite, le capacità misurate delle ruote, il limite PWM e la rampa del profilo.

Il controllore aggiorna la prua dalla bussola a ogni ciclo di guida. I FIX RTK continuano a fornire la posizione e a verificare lo spostamento. Se il bersaglio rimane dietro, ferma la riproduzione e riallinea il Rover manualmente e valida di nuovo la posa. Gli arresti compaiono nel journal con prefisso `[REPLAY]`. Dopo il neutro, il Rover restituisce il controllo alla guida manuale. Autopilota segnala un comando rifiutato quando la riproduzione ha ancora la trazione.

La velocità richiesta sulla traccia segue la velocità registrata per segmento, calcolata dalla distanza e dai tempi dei FIX. Se questi dati mancano o sono incoerenti, usa la velocità RMC registrata, se disponibile. Con una velocità registrata valida, accorciare il look-ahead non riduce di per sé la velocità richiesta. Rampa, arresto alla meta, controlli della velocità e capacità delle ruote in curva si applicano sempre. Sui tratti senza dati di velocità usa la crociera di profilo e, in rettilineo, il PWM registrato se disponibile. Se lo spostamento GNSS non raggiunge 20 cm per 1,5 s, aumenta il PWM della ruota più veloce verso almeno il 40%, conservando il rapporto di sterzata. Dopo 3 s senza progresso, se RMC e velocità tra FIX sono entrambe al massimo **0,10 m/s** e lo spostamento è inferiore a **0,10 m**, il recupero prova **50%, 60% e 70% PWM** sul lato più veloce, in sequenza con la rampa attiva. Ogni gradino dura **3 s** finché il Rover resta fermo. Per il tentativo servono la prua allineata, almeno **2 m** dal bersaglio finale del tratto e **2 m** di riserva oltre al margine geofence. Al primo movimento rilevato o quando vengono meno queste condizioni, torna al limite di velocità del comando ordinario. La corsa si ferma se manca progresso dopo l’ultimo gradino. Senza le condizioni per il recupero a gradini si applica lo stop dopo **6 s** senza progresso. Il registro riporta il gradino richiesto e quando viene raggiunto.

**Autocentraggio LiDAR · simulazione**. A Rover fermo seleziona la spunta, premi **Applica e valida** e verifica **Sì** nella colonna **Attivo**. La spunta parte disattivata ed è esclusa dai set salvati. Richiede HP e Rover aggiornati. La guida segue la traccia originale. La proposta è uno spostamento laterale dal centro del LiDAR, senza interventi sui motori.

Il calcolo usa tre scansioni distinte con supporto buono, larghezza 2,2–3,8 m, angolo entro 10°, scostamento massimo 20 cm e zona morta di 3 cm. Richiede FIX, velocità almeno 0,05 m/s, un rettilineo di almeno 7 m davanti e nessuna indicazione di testata, manovra o rallentamento. La pagina mostra il campione ricevuto, che può essere ritardato dalla sincronizzazione. Nel CSV guida consulta `centraggio_stato` e `centraggio_proposto_dx_m` (positivo a destra, vuoto se sospeso). Con **Registra tutto** la proposta è nel JSONL di guida in `drive.centering`.

**Trazione sui rettilinei** si regola a Rover fermo. Premi **Applica e valida** e verifica la colonna **Attivo**. Il cursore vale per la riproduzione supervisionata, resta escluso dai set e lascia invariata la missione. Il profilo permette 40–70% PWM con una fascia di ±10 punti entro i limiti impostati. Al 60% la fascia è 50–70%. Rampa, sterzo, rallentamento e vincoli di bordo possono portare i comandi dei singoli lati fuori dalla fascia.

La regolazione richiede, tra le altre condizioni, prua allineata, curvatura contenuta e almeno 2 m rettilinei davanti al Rover. Se l'anteprima a 3,5 m segnala curva o fine, il controllore può ridurre l'obiettivo al 50% o meno. In curva e sul raccordo riprende la regolazione ordinaria. Il PWM effettivo in curva dipende dalla manovra e può differire da quello della registrazione.

Il profilo usa soglie distinte per RMC e velocità tra FIX e una conferma di oltre **1 s** su campioni distinti. Il limite ordinario di velocità comandata è **0,50 m/s**. Solo sui rettilinei idonei il limite può salire a **0,90 m/s**. Un set precedente con massimo 0,50 m/s mantiene il limite inferiore. Confronta nel CSV `limite_set_m_s`, `limite_applicato_m_s` e `velocita_gps_m_s`. Il motivo dell'eventuale arresto compare nella pagina e nel journal insieme ai valori disponibili e agli ultimi PWM SX/DX.

Il calcolo tra FIX usa l'intervallo UTC dei messaggi GGA, compreso il passaggio a mezzanotte. L'ora di ricezione sul Raspberry resta il riferimento per l'età del dato. Un GGA ripetuto con la stessa ora UTC non rinnova il FIX. Un intervallo non crescente o uno scarto di oltre 1,5 s fra intervallo UTC e intervallo di ricezione interrompe la prova.

In una curva sulla traccia, dopo **3 s** senza uno spostamento GNSS di almeno **20 cm**, il recupero può allargare la curva per dare trazione anche alla ruota interna. Il riferimento per l’interna è la soglia di trazione del profilo, **40% PWM**. L’esterna resta entro il massimo del profilo, **70%**. Si applicano la rampa, il limite di velocità e i controlli GNSS e geofence. Se il Rover resta fermo dopo il recupero, la guida termina e riporta gli ultimi PWM.

Per le curve strette l’operatore ha richiesto una prova con **70% PWM all’esterno e 20% all’interno**. Prima di adottare questi valori, misura la risposta di entrambe le ruote al 70% e verifica velocità e margine di arresto. Per la svolta finale di aggancio si usa una sola ruota motrice.

## Registrazioni di riproduzione

**Registrazione errori automatica** conserva nel browser gli arresti che richiedono un recupero e le verifiche fallite. **Scarica registro errori** esporta motivo, ultimi PWM, segnalazioni di recupero e, quando disponibili, valori e soglie dei controlli falliti. Una disconnessione viene annotata anche se il browser non riceve il resoconto finale.

Con HP e Rover aggiornati, **Avvia riproduzione** registra nella memoria della scheda i campioni del ciclo di guida. Il Rover trasmette le posizioni GPS con ora del FIX e validità, prua, PWM comandato SX/DX, fase e avanzamento. **Riprendi traccia** aggiunge un tratto alla stessa prova. La mappa aggiorna in diretta i tratti con FIX valido e li mostra sopra la missione manuale. Le interruzioni del collegamento e gli eventuali campioni mancanti sono indicati nel resoconto. **Scarica traccia percorsa** genera un JSONL con righe `start`, `sample` e `stop` per ciascun tratto. Ricaricando o chiudendo la scheda, la registrazione temporanea va persa.

**Scarica dati guida (CSV)** esporta la prova selezionata, comprese le riprese. Prima di chiudere salva anche JSONL e registro errori. I campioni possono arrivare a blocchi mentre il registratore attende il FIX successivo. Solo i dati esportati usano gli scarti interpolati.

Per salvare anche sul Raspberry scegli **Registra tutto** sotto i download. Il pulsante video alternativo salva la traiettoria dei FIX e gli allegati USB 1 e LiDAR. Anche senza selezionare un pulsante il Rover registra automaticamente scostamenti e sensori per ogni segmento. Consulta [file e tempi di chiusura](telemetro-lidar.md#registrazione-completa-da-riproduzione) e [procedure per il PC](prove-anello-2026-12-17.md).

I client HP precedenti usano la registrazione di bordo. Nell'installazione standard i file si trovano in `/home/terminator/Documents/replay-runs/`. `ROVER_REPLAY_LOG_DIR` imposta un'altra cartella. Il journal indica il file con `[REPLAY] Log corsa`.

## Prestazioni sull'anello `giro2 IF` del 9 dicembre 2026

Le registrazioni dall'HP usano la missione salvata `giro2_IF_4d0fa828.json` di **40,61 m**. Il look-ahead è di **1,00 m**, il limite della velocità comandata di **0,50 m/s** e il limite di scostamento su traccia di **1,00 m**. Nei sette JSONL disponibili, gli altri parametri confermati coincidono. Le etichette dei file `x1.0` e `x1.6` non rispecchiano il guadagno confermato dal Rover, che in entrambi i casi è **1,2×**.

Lo scostamento è la distanza più breve dal tratto di riferimento vicino all'avanzamento del Rover. Per media, mediana, 95° percentile e massimo si conta una volta ogni FIX valido in fase `traccia`. L'area è l'integrale approssimato dello scostamento assoluto lungo la missione. La copertura riporta i metri per cui si dispone di dati integrabili. Gli scostamenti dai due lati si sommano. Le rotazioni e i riagganci vengono contati a parte.

| Inizio prova (ora italiana) | Guadagno attivo | FIX in traccia | Media | Mediana | 95° percentile | Massimo | Media tra 15 e 23 m | Rotazioni | Tempo in rotazione | Riagganci |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 14:35:22, riepilogo della prima prova | 1,2× | 159 | 21,1 cm | 19,0 cm | 47,3 cm | 54,3 cm | 34,0 cm | — | — | — |
| 14:39:00 | 1,2× | 453 | 19,2 cm | 15,3 cm | 48,8 cm | 68,7 cm | 39,7 cm | 9 | 44,6 s | 0 |
| 14:56:56 | 1,2× | 258 | 25,0 cm | 20,4 cm | 54,3 cm | 70,9 cm | 46,9 cm | 4 | 19,2 s | 0 |
| 15:19:36 | 1,8× | 253 | 12,5 cm | 8,8 cm | 38,9 cm | 52,2 cm | 21,4 cm | 6 | 31,7 s | 0 |
| 15:25:00 | 0,8× | 235 | 19,3 cm | 16,3 cm | 47,9 cm | 71,5 cm | 33,8 cm | 12 | 78,6 s | 0 |
| 15:32:12 | 2,6× | 214 | 18,3 cm | 12,0 cm | 51,8 cm | 59,3 cm | 36,9 cm | 4 | 15,5 s | 0 |
| 15:37:31 | 10× | 532 | 4,9 cm | 3,7 cm | 13,5 cm | 23,1 cm | 5,5 cm | 10 | 80,8 s | 2 |
| 16:12:10, due segmenti | 20× | 690 | 5,3 cm | 3,4 cm | 16,1 cm | 29,0 cm | 8,3 cm | 6 | 51,3 s | 1 |

Il primo JSONL delle 14:35 non era disponibile al momento del ricalcolo dei tempi. I sette export disponibili hanno orari distinti e nessun FIX condiviso fra le prove. L'export a **20×** contiene due segmenti. Il primo termina al limite di durata della rotazione (**15,1 s** con limite di **15 s**), il secondo termina con **Arresto operatore**, come gli altri export.

### Aree e velocità per giro

La velocità media di avanzamento è la distanza lungo la missione divisa per il tempo trascorso fra due passaggi al punto zero. Include le pause di avanzamento e le rotazioni. Per i due giri quasi completi indicati come stimati si usa il primo o l'ultimo campione disponibile come estremo. I numeri dei giri sono quelli della pagina HP e comprendono l'eventuale giro parziale iniziale. La tabella riporta i giri con almeno il 95% di copertura.

| Prova | Giro | Area stimata | Copertura dell'area | Tempo | Velocità media di avanzamento |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1,2× · 14:39 | 2 | 7,94 m² | 40,61 m | 135,2 s | 0,300 m/s |
| 1,2× · 14:39 | 3 | 8,75 m² | 40,61 m | 128,9 s | 0,315 m/s |
| 1,2× · 14:39 | 4 | 7,94 m² | 40,61 m | 131,0 s | 0,310 m/s |
| 1,2× · 14:56 | 2 | 8,58 m² | 40,61 m | 127,1 s | 0,319 m/s |
| 1,8× | 2 | 4,35 m² | 40,61 m | 136,9 s | 0,297 m/s |
| 1,8× | 3 | 4,40 m² | 40,61 m | 125,0 s | 0,325 m/s |
| 0,8× | 2 | 6,78 m² | 40,61 m | 136,3 s | 0,298 m/s |
| 2,6× | 2 | 5,78 m² | 40,55 m, parziale | 132,1 s, stimato | 0,307 m/s |
| 10× | 1 | 1,19 m² | 40,20 m, parziale | 144,8 s, stimato | 0,279 m/s |
| 10× | 2 | 2,74 m² | 40,49 m, parziale | 138,9 s, stimato | 0,292 m/s |
| 10× | 3 | 1,78 m² | 40,29 m, parziale | 165,0 s | 0,246 m/s |
| 10× | 4 | 2,10 m² | 40,50 m, parziale | 128,9 s | 0,315 m/s |
| 20× | 2 | 1,89 m² | 40,34 m, parziale | — | — |
| 20× | 3 | 1,96 m² | 39,87 m, parziale | — | — |
| 20× | 4 | 1,90 m² | 40,61 m | 122,1 s | 0,333 m/s |
| 20× | 5 | 1,46 m² | 40,61 m | 120,7 s | 0,336 m/s |
| 20× | 6 | 1,93 m² | 40,61 m | 117,3 s | 0,346 m/s |

Nel primo giro a 10× la traccia utile parte dal metro **0,17**. Il confine con il secondo giro è stimato dal progresso registrato durante un riaggancio che supera lo zero. I giri 3 e 4 hanno entrambi i passaggi cronometrabili, con lacune nell'area calcolata. A 20×, i giri 2 e 3 hanno copertura parziale a cavallo dell'arresto e della ripresa. Per la velocità si usano solo passaggi registrati nello stesso segmento.

### Risultato e verifica successiva

- **1,8×** ha ridotto a circa **4,4 m²** l'area dei due giri completi e ha concluso la prova senza riagganci automatici. A **2,6×** sono aumentati la mediana, il picco e l'errore nel tratto 15–23 m.
- **10×**, scelto come valore predefinito dopo la prova, ha seguito la linea più da vicino in marcia, con **3,7 cm** di mediana. Escludendo un metro di avanzamento prima e dopo ciascuna rotazione, restano **482 FIX**, con una mediana di **3,7 cm** e un massimo geometrico di **22,9 cm**. La precisione in marcia coesiste con due riagganci alla chiusura dell'anello. Il giro più lento cronometrato è durato **165 s**.
- **20×** ha completato tre giri dopo la ripresa, con **1,46–1,93 m²** di area e **0,333–0,346 m/s** di velocità media di avanzamento. Rispetto a 10× la mediana migliora di **3 mm**, mentre crescono l'errore medio, il 95° percentile e il massimo. Il picco di **29,0 cm** si trova al metro **34,91** del primo giro. L'arresto per durata della rotazione distingue questa prova dai risultati a 10×.
- Le rotazioni vicino a fine giro si osservano già a **1,8×** e **2,6×**. A **10×** si ripetono attorno al metro **39,45**, dove la traccia salvata contiene segmenti molto corti con bruschi cambi di direzione. La verifica successiva può confrontare la stessa prova con una chiusura raccordata, validata dentro il geofence, e lo stesso guadagno. Il confronto attuale riguarda un solo anello, con punti di avvio e numeri di giri diversi.
- Nei FIX a **10×**, i tre scostamenti geometrici maggiori in fase traccia sono **23,14 cm** al metro **0,20** del giro **4**, **22,93 cm** al metro **35,34** del giro **3** e **21,21 cm** al metro **35,08** del giro **2**. A posa invariata, spostare il bersaglio da **1,00 m** a **1,50 m** avanti lascia sopra i **45°** l'angolo di tutte e quattro le prime rotazioni alla chiusura. Lo riduce invece sotto soglia in due rotazioni successive. Il ricalcolo usa le pose registrate e non simula l'effetto sul moto del Rover.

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

Il controllo del modulo stampa `terminator-replay-v3 5.0 4.0 0.1 20.0` con i valori di questa versione. Se compare `ModuleNotFoundError`, verifica che `git remote -v` mostri il repository Rover e che il checkout contenga `modules/web_replay.py`. La risposta `{"status": "ready"}` conferma che il servizio risponde. Aggiorna anche il checkout HP e ricostruisci l'Hub.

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
