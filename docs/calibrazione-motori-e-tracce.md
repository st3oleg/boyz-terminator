# Calibrazione motori e dati delle tracce

**Aggiornato:** 2 dicembre 2026. Le misure del 23 novembre restano il riferimento del profilo attuale.

**Stato.** Il profilo sperimentale usa le acquisizioni RTK FIX dei rettilinei al 40%, 50%, 60% e 70%, in avanti e in retromarcia. La risposta in guida automatica va verificata sul Rover fisico.

## Trim differenziale

La pagina `static/autopilota.html` include il cursore **Trim differenziale** da `-20%` a `+20%`, a passi dell'1%. Il valore viene inviato al server, applicato prima di `MotorDriver.set_motors()` e salvato in `/home/terminator/Documents/motor_calibration.json` (percorso predefinito; si può cambiare con `MOTOR_TRIM_CONFIG_PATH`). Se il file non esiste, si parte da `MOTOR_TRIM_PCT` o da `0%`.

La correzione è relativa al comando nominale:

```text
SX effettivo = SX nominale × (1 − trim / 100)
DX effettivo = DX nominale × (1 + trim / 100)
```

Il risultato è arrotondato a percentuale intera e limitato a `-100…+100%`. Un trim positivo aumenta DX e riduce SX; è il verso che tende a correggere una deriva verso destra in marcia avanti. Un trim negativo fa l'opposto. Per esempio, `40%` nominale con trim `+5%` dà circa `38%` a SX e `42%` a DX. La media resta circa invariata.

Le barre PWM di Autopilota mostrano il comando d'uscita del Rover, che include trim, rampe e correzione dolce con A/D. Il cursore mostra il trim impostato. La traccia registra le percentuali nominali, le percentuali d'uscita e i PWM per l'analisi. Il comando PWM non misura la potenza elettrica o la velocità della ruota. Il sistema attuale non ha encoder né feedback di corrente.

## Dati salvati con la traccia

Il server salva in `missions/` JSON versione 3. Registra al massimo un campione per ogni nuovo aggiornamento GGA GNSS, tipicamente circa 1 Hz. Accetta coordinate non nulle con stato `FIX`, `FLOAT`, `DGPS` o `SINGLE`, purché l'aggiornamento sia recente (massimo 3 secondi); quindi una traccia non è automaticamente composta solo da FIX. Controllare `rtk_status` in ogni punto e filtrare a FIX per analisi RTK.

Ogni punto comprende:

- latitudine, longitudine, quota, timestamp fix ed età del fix;
- qualità RTK, satelliti, velocità e course over ground;
- yaw, pitch, roll ed età dell'ultimo dato IMU;
- ultimo comando motore ed età del comando;
- trim, comandi nominali SX/DX, uscite percentuali applicate al driver e PWM SX/DX;
- stato dry-run e connessione, byte ricevuti ed età delle correzioni RTCM.

Il blocco `diagnostic_events` registra gli eventi di comando, trim, stop, dry-run e watchdog con i valori nominali e quelli inviati al driver. Questi dati sono solo diagnostici: non entrano nel calcolo del Pure Pursuit e non cambiano i comandi.

## Prove manuali del 23 novembre 2026

| File | Percorso | Campioni RTK FIX | Esito |
| --- | --- | ---: | --- |
| `avantiDritto1_1795443165.json` | Avanti e retromarcia, trim `0%` | 49/49 | A `100/100` nominali, uscite SX/DX `100/100`. In avanti, variazione di yaw di circa 45° dopo 15 m. |
| `avantiDrittoTrim10sx_1795443244.json` | Avanti e retromarcia, «+10 SX» | 58/58 | Il JSON registra trim `−10%`. A `100/100` nominali, uscite SX/DX `100/90` per saturazione di SX. In avanti, variazione di yaw di circa 60° dopo 15 m. |
| `MappaComandoGiusta_1795443596.json` | Andata e ritorno, come descritto dall'operatore | 134/134 | La prova Pure Pursuit usa solo la geometria dal punto 1 al 46 e la percorre in avanti. I PWM storici non sono usati per calibrare o ripetere i comandi. |

Il confronto a circa 15 m usa lo yaw della IMU registrato rispetto alla partenza di ogni passaggio. Gli orientamenti iniziali e le lunghezze complessive differiscono. Le uscite nel JSON confermano che il software applica il trim. La dashboard mostra intenzionalmente i valori nominali; per verificare il trim si confrontano `motor_left_pct` / `motor_right_pct` con `motor_left_output_pct` / `motor_right_output_pct` e `motor_left_us` / `motor_right_us`.

Durante le prove è stato segnalato che il copertone ruota sul cerchione e che le ruote scivolano sul terreno. Il GNSS registra il movimento del rover anche in presenza di slittamento. Queste tracce non permettono di isolare lo sbilanciamento dei motori o di scegliere un trim stabile.

Per verificare il trim dopo la riparazione, servono passaggi manuali comparabili in avanti della stessa lunghezza, sullo stesso fondo e con lo stesso allineamento iniziale. Confrontare prima trim `0%` e poi, in una prova separata, il trim `+5%` sullo slider, che favorisce DX. Tenere uguali i comandi nominali ed evitare correzioni di sterzo durante il tratto misurato. Il valore `80/80` discusso era un esempio per evitare la saturazione. Scegliere un gradino basso al quale il rover procede regolarmente. Valutare lo scostamento laterale da una retta di riferimento e la variazione di yaw sulla stessa distanza. La prova con trim è distinta dalla raccolta a trim zero per la curva velocità/comando.

## Misure con le ruote riparate

Le tre registrazioni del 23 novembre sono salvate in `missions/`. Per le stime sono stati selezionati intervalli in avanti, con PWM stabile, trim zero, GNSS FIX e IMU recente.

| File | PWM SX/DX | Punti FIX | Risultato |
| --- | ---: | ---: | --- |
| `20trattino20_1795449222.json` | 20/20 | 24/24 | Spostamento quasi nullo. Il livello è escluso dalla curva perché il movimento è dell'ordine del rumore GNSS. |
| `30trattino30_1795449307.json` | 30/30 | 75/75 | Mediana 0,0835 m/s su 59 intervalli a 30%. Il file contiene anche comandi più alti, esclusi da questa stima. |
| `50trattino50_1795449400.json` | 50/50 | 84/84 | Mediana 0,3352 m/s su 8 intervalli stabili, con valori tra 0,2969 e 0,3938 m/s. La stima per lato è 0,3390 m/s SX e 0,3302 m/s DX. |

Le velocità SX e DX sono stime ottenute dalla velocità GNSS e dalla variazione di yaw IMU, assumendo una carreggiata di 0,68 m e un modello differenziale. Il valore di carreggiata è quello del modello `robot_reale.wbt`. La stima risente dello slittamento sul fondo e non misura il regime delle ruote. Il confronto delle direzioni di spostamento nelle tracce conferma il segno `imu_yaw_sign: +1` nella convenzione est/nord del controllore.

La registrazione a 50% termina con uno `watchdog_stop`. L'operatore ha riferito di aver provato separatamente il pulsante fisico tre volte. Il profilo riporta la sua conferma. La registrazione GNSS a circa 1 Hz non consente di misurare con precisione la distanza di arresto del pulsante.

## Ricavare una curva velocità/comando

In **Plancia** sull'HP, la GCS risponde a una richiesta di presenza entro **1,5 s**. Il Rover controlla la presenza ogni **0,2 s** e azzera i comandi dopo oltre **4 s** dall'invio dell'ultima richiesta confermata, alla chiusura del WebSocket o se l'invio della richiesta supera **0,25 s**. **Vecchio Autopilota** (`/automatico.html` sul Rover) invia un heartbeat ogni **0,8 s**, con watchdog di **2,6 s**.

Puoi tenere aperti Autopilota diretto e Riproduzione insieme. Se una traccia è in corso, il primo tasto di guida in Autopilota mette la corsa in pausa e azzera i comandi. Dopo la conferma, il tasto successivo comanda la guida manuale. Per ripartire, ferma il Rover e usa **Riprendi traccia** oppure **Aggancia da qui** se hai cambiato la posa.

Quando il watchdog interviene o cade il WebSocket mentre il client ha la trazione, il Rover scrive una riga `[TELEOP]` nel journal, anche senza una registrazione attiva. La riga riporta il motivo, il protocollo, l'ultimo comando e i PWM comandati SX/DX prima e dopo l'arresto. Per GCS include le ultime **12 richieste** con età ed esito, oltre al tempo di risposta quando disponibile. Per il collegamento legacy include l'età dell'ultimo heartbeat. I PWM descrivono i comandi software. Durante una registrazione manuale, il JSON include anche `watchdog_stop` in `diagnostic_events`. [Diagnostica della supervisione in Riproduzione](riproduzione-traccia.md#controlli-di-arresto-dalla-pagina-hp)

```bash
sudo journalctl -u terminator-rover.service --since today --no-pager | grep -F '[TELEOP]'
```

Il journal registra anche i PWM con il prefisso `[PWM]`. `event=change` riporta ogni variazione della coppia mandata a `lgpio`, anche se dura meno di un ciclo di telemetria. `event=hold` ripete l'ultima coppia circa ogni secondo quando almeno un lato resta fuori dal neutro. `at` indica l'ora UTC del campione. `sx_us` e `dx_us` sono le durate degli impulsi comandati in microsecondi. **1500 µs** corrispondono al neutro. Il log osserva le richieste software al GPIO. La misura del segnale fisico richiede strumentazione sui pin.

```bash
sudo journalctl -u terminator-rover.service -n 0 -f -o short-iso \
  | grep --line-buffered -E '\[(PWM|TELEOP)\]'
```

Il 2 dicembre l'operatore ha riportato le acquisizioni `cal_50_avanti`, `cal_50_indietro`, `cal_90_avanti` e `cal_90_indietro`. Ha osservato che il motore sinistro a volte restava fermo. Le acquisizioni vanno analizzate prima di cambiare il profilo e il gradino al 90% è fuori dal tetto del profilo attuale. Durante il passaggio al manuale dopo il giro ad anello, la causa individuata dall'operatore era la sicura fisica ancora inserita. [Codice 0 di inizio dicembre](codice-0-inizio-dicembre.md)

Il **7 dicembre 2026** l'operatore ha osservato che sull'erba il Rover in genere resta fermo sotto **40% PWM**. Nei tratti di calibrazione sull'erba usa il **40%** come primo gradino da verificare. Il vecchio punto al **30%** è storico e non va usato come comando stabile di marcia su questo fondo. Registra se ciascun lato riesce a partire da fermo e a mantenere il moto. Annota eventuali stalli, slittamenti o variazioni del fondo.

| Prova | Nome | Dati da conservare |
| --- | --- | --- |
| Rettilineo in avanti | `cal_40_avanti`, `cal_50_avanti` | JSON originale, FIX, PWM effettivi SX/DX, tempo, spostamento e deriva. |
| Rettilineo indietro | `cal_40_indietro`, `cal_50_indietro` | Stessi dati. Usa una registrazione nuova se una ruota si è fermata nella precedente. |
| Rotazione nei due versi | `cal_dx-40_sx+40`, `cal_dx+40_sx-40` se questi sono i valori effettivi | PWM firmati, yaw WT9011DCL, FIX e spostamento del telaio. Torna a zero tra i due versi. I nomi al 50% descrivono un eventuale secondo gradino, dopo una prova controllata al 40%. |

Esegui le prove manuali in area libera, con apparato di taglio scollegato e arresto fisico accessibile. Le rotazioni verificano verso, velocità angolare e spostamento del telaio. Per comporre le curve delle singole ruote usa misure per lato oppure stime da rettilinei con posizione, yaw e carreggiata reale. Il CSV diagnostico qui sotto raggruppa i rettilinei per comando e stima la velocità del telaio. Esclude i comandi opposti delle rotazioni.

`tools/analyze_motor_calibration.py` crea un CSV diagnostico con velocità mediana, minima e massima per livello motore. Calcola la velocità dallo spostamento fra posizioni GNSS consecutive e dai timestamp del fix; non usa la velocità istantanea del ricevitore.

Sono usati solo intervalli con:

- `FIX` su entrambi i campioni;
- dry-run disattivato e trim `0%`;
- uscite motore uguali e non nulle sui due lati;
- almeno 2 secondi dall'ultimo comando a ciascun campione;
- intervallo temporale positivo e non superiore a 2,5 secondi.

Procedura per acquisire i dati:

1. Caricare i file software aggiornati sul Rover e riavviare il server.
2. In area aperta e sicura, con apparato di taglio disabilitato, attendere un FIX stabile.
3. Impostare trim `0%` e dry-run spento; registrare una missione nuova.
4. Percorri tratti rettilinei separati ai gradini concordati. Sul fondo erboso di questa prova parti dal 40%. In Autopilota **W/S** cambiano avanzamento e **Q/E** impostano una curva a gradini. Dopo 0,15 s dall'ultimo cambio della richiesta, il Rover raggiunge il nuovo gradino con una rampa di 0,5 s. **A/D** aggiungono una correzione temporanea fino a 5 punti PWM per lato, in versi opposti, con una rampa di 0,5 s. La correzione rientra in 0,1 s al rilascio. Per la calibrazione mantieni ogni gradino stabile per alcuni secondi e registra separatamente il verso inverso. **Spazio** e **STOP** annullano le rampe e arrestano la trazione immediatamente al ricevimento del comando.
5. Fermare e salvare la missione. Copiare il JSON sul PC o eseguire lo script direttamente sul Rover:

```bash
python3 /home/terminator/Documents/tools/analyze_motor_calibration.py /home/terminator/Documents/missions/<nome_traccia>.json
```

Lo script scrive `<nome_traccia>.calibration.csv` accanto al JSON. L'analisi richiede i campi motore, assenti nella traccia storica `Fix_1.json`. Il CSV misura la velocità del telaio. Le stime separate SX/DX del profilo usano anche lo yaw IMU.

Se il campo presenta molte buche, scegliere prima un rettilineo il più possibile regolare e sicuro. Fare 2–3 passaggi comparabili, eventualmente nei due versi, permette di individuare valori anomali; ripetere gli stessi sobbalzi non elimina l'effetto sistematico del terreno su trazione e assetto. Annotare ed escludere i segmenti con sobbalzi marcati o perdita di `FIX`. Se non esiste un tratto adatto, usare la sessione solo come diagnostica a bassa velocità e rimandare la stima della curva. Tenere l'apparato di taglio disabilitato e pronto l'arresto. La registrazione accetta anche punti `SINGLE`/`FLOAT`: prima dell'analisi controllare la qualità di ogni campione. Per avvio RTCM e diagnosi del mancato FIX, vedere [Analisi e verifica GPS RTK](gap_analisi_risoluzione_GPSRTK.md#procedura-ripetibile).

## Profilo per Pure Pursuit

`profilo_guida.json` contiene quattro curve con punti `[m/s, PWM %]` a 0%, 40%, 50%, 60% e 70%, una per lato e verso. I punti sono stime dai rettilinei, ottenute proiettando lo spostamento GNSS lungo l'asse del telaio e combinandolo con la velocità angolare IMU. Il calcolo usa 0,68 m di carreggiata e corregge la posizione dell'antenna, centrata lateralmente e arretrata di 5 cm. Il controllore da terminale interpola le curve e applica una rampa di 20 punti percentuali al secondo. I JSON originali sono nell’archivio Registrazioni dell’HP. La copia locale è in `missions/calibrazioni-hp/` e i nomi dei file sono in `calibration_sources`.

Al 40%, le due prove a ruota singola hanno prodotto rispettivamente 3,46 °/s con SX attiva e 4,95 °/s con DX attiva. La media dei moduli è 4,20 °/s. Nello stesso verso della prova con SX attiva, la prova con SX +40% e DX −40% ha dato 2,35 °/s. La media tra queste due configurazioni è 2,91 °/s, calcolata prima di arrotondare. Queste medie descrivono le prove e restano riferimenti diagnostici. Peso, pendenza, buche ed erba possono cambiare la risposta da un tratto all'altro.

Per un controllo adattativo, le curve danno il comando iniziale. Lo yaw aggiornato permette di correggere la rotazione misurata e ogni nuovo fix RTK permette di correggere avanzamento e scostamento dalla traccia. Le correzioni vanno limitate e sospese quando le misure sono vecchie, incoerenti o indicano uno stallo.

Il **2 dicembre 2026 alle 15:39:47** il kernel del Raspberry ha registrato sottotensione. `vcgencmd get_throttled` ha restituito `0x50000`, che indica sottotensione e throttling avvenuti da quando il Raspberry è stato acceso. Il rilevatore è sul Raspberry e monitora la sua alimentazione a 5 V. Per isolare la causa, confronta la tensione al Raspberry, all'ingresso del suo convertitore e ai morsetti di alimentazione del driver durante il disturbo. Prima di scegliere la capacità, misura ampiezza e durata del calo, corrente del carico e limiti del convertitore. [Rilevamento della sottotensione](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html) · [Flag di get_throttled](https://www.raspberrypi.com/documentation/computers/os.html#get_throttled)

Il profilo imposta crociera a **0,27 m/s**, limite GNSS a **0,50 m/s**, tetto a **70% PWM per lato** e margine geofence a **1 m**. Sono parametri per il collaudo supervisionato. Comandi e stato della prova sono nella [guida di riproduzione](riproduzione-traccia.md#controllore-locale-sul-raspberry).

## Simulazione Webots su Fix_1

Nel progetto Webots è presente `worlds/Fix_1_test.wbt`, con GPS WGS84 e IMU attivi sul modello del rover. Il controller `fix1_pure_pursuit` carica la traccia `controllers/rover_bridge/missions/Fix_1.json` e riusa `modules/pure_pursuit.py` dal repository Rover. Il ricevitore simulato aggiorna il GPS a 1 Hz. Il controller registra log JSONL con errore laterale, flag di correzioni e comandi/setpoint motore Webots in `controllers/rover_bridge/runs/`.

In questa simulazione i punti `FIX` rappresentano soltanto che le correzioni sono considerate disponibili: Webots non riproduce il flusso RTCM binario e non apre una connessione NTRIP. I setpoint dei motori simulati e i parametri di crociera non sono potenze né velocità calibrate del rover reale. Per aprire il mondo e usare i controlli, seguire il [README Webots](../../webots/README_webots.md).

## File coinvolti

- `telemetry_server.py`: trim, persistenza, metriche nei punti, eventi diagnostici e payload di telemetria.
- `static/autopilota.html`: cursore trim e visualizzazione separata dai comandi nominali.
- `modules/pure_pursuit.py`: geometria Pure Pursuit condivisa da Webots, anteprima e controllore.
- `modules/follow_route.py` e `profilo_guida.json`: controllo supervisionato in avanti e calibrazione sperimentale.
- `tools/analyze_motor_calibration.py`: estrazione CSV passiva.
- `missions/Fix_1.json`: traccia FIX storica senza campi potenza motore.
