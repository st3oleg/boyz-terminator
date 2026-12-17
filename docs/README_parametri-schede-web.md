# Parametri operativi delle schede web

I valori sono quelli del codice. Il profilo di guida e la configurazione della missione possono imporre limiti più stretti. I tempi delle schede di consultazione riguardano il caricamento dei dati. Le soglie di arresto della trazione sono applicate dal Rover.

## Riproduzione HP · Motivo blocco

La pagina mostra testo bianco, etichetta **Alert** con pallini arancioni durante un'attesa o un recupero, ed etichetta **WARNING** con pallini rossi dopo uno STOP. «Meta raggiunta», «Pausa operatore», «Ingresso allineato» e «Raccordo verificato» sono stati informativi. Un errore di validazione prima della partenza è un Alert di avvio bloccato.

Ogni anomalia temporizzata conta dal proprio primo rilevamento. Il rientro di un'anomalia azzera solo il relativo contatore. Se un sensore è temporaneamente indisponibile, restano memorizzati l'inizio delle anomalie che dipendono da quel sensore e il requisito di un nuovo campione dove previsto. L'Alert riporta separatamente i tempi delle anomalie in conferma. I controlli di mancato avanzamento e mancata rotazione conservano il tempo già accumulato durante una pausa a motori fermi e tornano a contare quando riprende la manovra. La durata della missione continua a decorrere durante le pause.

| Evento | Alert arancione | WARNING rosso | Quando parte l'orologio |
| --- | --- | --- | --- |
| Perdita del FIX RTK | FLOAT · ultimo FIX … s fa · ricerca FIX. Mostra lo stato RTK effettivo o FIX scaduto. | Ripresa RTK scaduta · 60 s, con stato RTK o posa ferma non confermata. | L'età parte dall'ultimo FIX valido. La finestra di recupero parte dal primo controllo fallito a motori a zero. La ripresa è possibile dopo almeno **5 s**, con FIX valido e posa ferma, entro **60 s**. |
| FIX tornato | FIX tornato · attesa posa ferma. | Posa ferma non confermata · ripresa RTK scaduta. | Prosegue la finestra avviata alla perdita del FIX. |
| Presenza, server HP o WebSocket | Supervisione in attesa, server HP non raggiungibile o collegamento interrotto · tentativo di riconnessione. | Comando di presenza operatore scaduto, connessione con l'operatore interrotta o chiusa, resoconto Rover non ricevuto, recupero HP scaduto o posa ferma non confermata. | L'età di presenza parte dall'invio dell'ultima richiesta confermata. I **5 s** di recupero partono dalla prima perdita rilevata. |
| Errore laterale in traccia o nel raccordo | Errore laterale · misura / limite · verifica. Se parte il recupero, riaggancio automatico. | Errore laterale oltre il limite o riaggancio automatico non riuscito. | Dal primo superamento. La conferma richiede **oltre 1 s** e un FIX successivo. Il riaggancio ha un proprio timer. |
| Geofence | Rover fuori geofence se la distanza dal bordo è negativa, oppure margine insufficiente, anche in ingresso o in rotazione. | Stessa causa allo STOP con misura e limite, se disponibili. | Dalla prima violazione. Se è prevista la conferma, **oltre 1 s** e un FIX successivo. Alcuni controlli di ingresso fermano al primo riscontro. |
| Correzioni RTCM | Correzioni non connesse o scadute. Il dettaglio include dato indisponibile o orario futuro se rilevati. | Stessa causa se persiste. | Età dall'ultima correzione, limite predefinito **4 s**. Conferma da oltre **1 s** dal primo controllo fallito. |
| Bussola IMU | Bussola assente, scaduta o da calibrare, con misura di età se disponibile. | Stessa causa se persiste. | Età dall'ultimo campione, limite predefinito **0,5 s**. Conferma oltre **1 s** dal primo controllo fallito. |
| Dati GNSS incoerenti o velocità anomala | Posizione non valida, velocità negativa o non valida, intervallo FIX incoerente, ora FIX mancante, timestamp non crescente, velocità o spostamento tra FIX oltre il limite. Anche rallentamento preventivo. | Causa confermata, con misure e limiti disponibili nei controlli. | Dal primo dato anomalo. Per eccesso di velocità, **oltre 1 s** e un nuovo campione anomalo della stessa fonte. |
| Orientamento o bersaglio | Direzione GNSS e IMU incoerenti o spostamento GNSS opposto alla prua. | Stesse cause se confermate. Stop diretti possibili per orientamento iniziale mancante, mancato allineamento, spostamento GNSS incoerente nel raccordo, bersaglio dietro al Rover o rotazione indisponibile. | Dalla prima anomalia se prevista conferma. All'evento per uno STOP diretto. |
| Rotazione | Rotazione lenta · nuovo tentativo PWM, deriva in verifica o superamento del bersaglio. Al primo superamento rilevato i motori vanno a zero. Se è confermato, parte il riaggancio in avanti. | Rotazione senza progresso, nel verso opposto, incompatibile con il limite di velocità o riaggancio indisponibile o fallito dopo deriva o superamento del bersaglio. | Il timer di mancato progresso parte all'inizio della rotazione, si rinnova ogni **5°** e vale **15 s**, regolabili da **3 a 15 s**. Il superamento si conferma dopo **oltre 1 s** dal primo rilevamento. Da lì parte il timer del riaggancio. |
| Trazione senza avanzamento | Recupero trazione · tentativo PWM. | Rover fermo nonostante il comando di trazione. | Dall'ultimo progresso di **0,20 m**. Recupero da **3 s**, **3 s** a gradino. Senza gradini, oltre **6 s** adattivo o **4 s** non adattivo. |
| Ingresso o riaggancio | Attesa posa ferma, ingresso superato o ricerca nuovo raccordo. | Posa ferma non confermata, fuori dalla zona di ingresso, riaggancio non riuscito o nessun raccordo compatibile. | **5 s** dall'inizio della fase di conferma della posa. Almeno **2 s** d'attesa nel riaggancio. |
| Ciclo di guida o durata missione | — | Ritardo nel ciclo di controllo o tempo massimo della prova raggiunto. | Dal ciclo precedente, limite **1 s** web o **0,5 s** non adattivo. La durata missione parte quando inizia la guida. |
| STOP esplicito, cambio controllo o guasto | — | Arresto operatore o da teleoperazione, dry-run, servizio Rover in arresto, errore di trazione, trazione disabilitata. In manovra manuale anche presenza scaduta, collegamento interrotto o errore del comando. | All'evento, salvo il watchdog della manovra manuale. |

Durante la rotazione il JSONL della traccia riporta `target_heading_deg`, con **0° a nord** e angoli crescenti in senso orario, e `target_heading_error_deg`, positivo per una correzione a sinistra e negativo per una correzione a destra. La diagnostica salva lo stesso dato negli eventi di rotazione e conserva l'ultimo campione angolare con il suo timestamp in `last_rotation`.

Fonti [controllore di guida](../modules/follow_route.py), [sensori e geofence](../modules/route_replay.py), [stati WebSocket di Riproduzione](../modules/web_replay.py).

## Riproduzione e Autopilota · Supervisione e comandi

| Scheda o modalità | Parametro | Valore | Origine del timer ed effetto |
| --- | --- | --- | --- |
| Riproduzione HP | Risposta singola e scadenza complessiva | **1,5 s** e **4 s** | Dall'invio della richiesta corrente e dall'invio dell'ultima richiesta confermata, rispettivamente. In corsa una richiesta scaduta fa mettere i motori a zero e avvia il recupero. Prima dell'avvio, una risposta scaduta viene scartata. |
| Riproduzione HP | Finestra di recupero del collegamento | **15 s** | Dalla pausa di presenza o dalla chiusura rilevata dal Rover. La trazione resta a zero e una nuova conferma valida chiude la finestra. Su un nuovo socket il Rover riusa il punto di arresto, rivalida posa e raccordo e attende la conferma sulla sessione validata. Per il recupero automatico lascia aperta la pagina Riproduzione, anche in secondo piano. Se la presenza manca alla scadenza, serve un comando di ripresa. |
| Riproduzione HP | Perdita simultanea di FIX e collegamento | **60 s GPS**, **15 s collegamento** | Ogni timer parte al rilevamento della propria anomalia. Se torna il collegamento mentre il GPS è in FLOAT, la trazione resta a zero e il recupero GPS conserva la sua scadenza originale. La ripresa richiede un FIX valido e una posa ferma confermata. |
| Riproduzione HP | Riapertura socket e disponibilità HP | **tentativo subito**, poi ogni **5 s** | Il browser tenta di riaprire un WebSocket chiuso e controlla l'endpoint HP `/healthz` ogni **5 s** durante la guida, con timeout HTTP di **1,5 s**. Dopo il primo errore HP tenta una verifica immediata. Un nuovo collegamento dopo la finestra rende disponibile la ripresa manuale. |
| Riproduzione HP | Silenzio del socket nel worker | **5 s** | Dall'ultimo segnale di controllo ricevuto durante la corsa. Il worker riapre il collegamento se resta silenzioso. |
| Autopilota sul Rover (GCS) | Risposta singola e scadenza complessiva | **1,5 s** e **4 s** | Dall'invio della richiesta corrente e dall'ultima richiesta confermata, rispettivamente. Arresto se la GCS ha la trazione e scade la presenza. |
| Riproduzione HP e GCS diretta | Invio WebSocket e ciclo nominale | **0,25 s** e **0,2 s** | Dall'inizio della trasmissione e a ogni iterazione di supervisione. Un invio fallito ferma la trazione attiva. In Riproduzione può essere tentata una nuova connessione. |
| Riproduzione HP e GCS diretta | Avviso pagina | **2 s** | Dall'ingresso in Pronto o In corso e poi dal segnale di presenza nella pagina HP. Nella GCS parte dall'ultimo segnale di presenza ricevuto. |
| Autopilota dell'HP e comandi a scatti in Riproduzione | Watchdog heartbeat | **2,6 s** | Dall'ultimo heartbeat ricevuto dal Rover. Invio nominale ogni **0,8 s** in Autopilota HP e **0,4 s** durante il comando a scatti. |
| Riproduzione HP · manovra con tasto tenuto | Scadenza manovra e singola risposta | **0,8 s** e **0,4 s** | Dall'inizio della manovra fino alla prima conferma, poi dall'invio dell'ultima richiesta confermata. La risposta singola si misura dall'invio della richiesta corrente. |
| Autopilota · sterzo manuale | Rinnovo correzione di sterzo | **0,35 s** | Dalla sterzata o dall'ultimo rinnovo. Rilascia la correzione di sterzo. |
| Controllo manuale e automatico | WebSocket chiuso | Alla rilevazione | Ferma i motori della sessione attiva. |
| Riproduzione da terminale | Presenza tramite spazio | **0,8 s** | Dall'ultima pressione ricevuta. |

## Riproduzione HP · Avvio, profilo e recupero

| Parametro | Valore | Origine o effetto |
| --- | --- | --- |
| Apertura collegamento | **4 s** | Dal tentativo di apertura del WebSocket o dalla richiesta iniziale delle capacità. |
| Validazione posa, ripresa, ingresso | **5 s** | Dall'inizio della rispettiva verifica. Per validazione e ripresa, due FIX a motori a zero con distanza massima **0,15 m**. |
| Validità riferimento e attesa avvio | Fino a **120 s** | Dall'acquisizione del riferimento. La posa attuale può differire fino a **0,50 m** in validazione. |
| Selezione HP e recupero manuale del punto | **30 min** e **10 min** | Dalla conferma della selezione sull'HP e dal salvataggio del punto di arresto, rispettivamente. |
| Calibrazione GNSS manuale | **10 s** di misura e **25 s** per confermare la posa ferma | Dal messaggio «Misura in corso» e dall'inizio della verifica di posa sul Rover. |
| Traccia aperta | Almeno **120 s** o **30 s + 1,25 × lunghezza / crociera**, se maggiore | Dall'avvio. Eventuale raccordo aggiunge **20 s + 1,25 × lunghezza raccordo / crociera**, più la riserva prevista per l'ingresso. Un anello ripetuto ha durata complessiva aperta. |
| Look-ahead | **1 m** nella riproduzione supervisionata | Distanza di selezione del bersaglio. Il set espone anche i riferimenti in curva. |
| Guadagno sterzo e scostamenti | Da **0 a 100** per il guadagno, scostamento regolabile da **0,25 m** al tetto di bordo | Controllo di guida in traccia e raccordo. Il set può ridurre i limiti di bordo. |
| Crociera, velocità massima e scala | Profilo di guida, scala da **0,5 a 1** | I limiti inviati dalla pagina vengono convalidati a bordo. |
| PWM minimo e massimo, rampa e margine | Profilo di guida, rampa regolabile a partire da **5 punti PWM/s** | Il set rispetta le curve motore e i limiti di bordo. Il margine può essere aumentato. |
| Trazione sui rettilinei | 40–70%, passo 1, iniziale 40% | In Riproduzione supervisionata, obiettivo per ruota entro ±10 punti, limitato dal minimo e dal massimo del set. A 50% la fascia è 40–60%, a 70% è 60–70%. Il limite di velocità comandata sui rettilinei è 0,90 m/s. Altrove resta 0,50 m/s. Un limite inferiore scelto nel set prevale. |
| Condizioni di applicazione | Controllo dei prossimi 2 m, entro 12° | Solo in traccia con correzioni contenute. Prima di curve e fine traccia, verifica anche i successivi 3,5 m per ridurre la richiesta verso il 50%. Rampa, limiti di velocità, sterzo, recupero e arresto hanno precedenza sulla fascia. Le soglie di arresto GNSS sono separate e invariate. |
| Età FIX, RTCM e IMU | Predefiniti **1,5 s**, **4 s**, **0,5 s** | Dall'ultimo dato del relativo sensore. Impostabili a bordo e nella missione da **0,1 s** al tetto predefinito. Il timeout di stato nel lettore GPS è **3 s**. |

Dettagli su validazione, movimento, limiti geometrici e profilo nella [guida Riproduzione](riproduzione-traccia.md).

## Altre schede web · Tempi di consultazione

| Scheda | Parametro | Valore | Quando scatta |
| --- | --- | --- | --- |
| Dashboard HP | Elenco dispositivi e richiesta di avvio | **8 s** e **35 s** | Dall'inizio della rispettiva richiesta HTTP. |
| Registrazioni HP | Operazioni sull'archivio | **18 s** | Dall'inizio della richiesta HTTP. |
| Riproduzione HP | Operazioni su archivio, presets e perimetri | **12 s** | Dall'inizio della normale richiesta HTTP all'Hub. |
| Mappa Rover e consultazione HP | Stato mappa in Riproduzione | **2,5 s** | Dall'inizio della richiesta al servizio mappa. |
| Mappa Rover | Widget e richieste perimetri | **4 s** e **5 s** | Dall'inizio della rispettiva richiesta HTTP. |
| Scatter Analysis Rover e HP | Richiesta dei campioni | **5 s** | Dall'inizio della richiesta HTTP. |

Le viste della mappa, dell'archivio e dei grafici usano questi timeout per segnalare l'indisponibilità dei dati.
