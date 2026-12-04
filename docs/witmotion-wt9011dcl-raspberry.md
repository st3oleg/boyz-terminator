# Collegare il WitMotion WT9011DCL al Raspberry del rover

## Configurazione verificata sulla base antenna

Il sensore WT9011DCL-BT50 si annuncia come `WT901BLE67`, con indirizzo `FC:5B:C2:31:D2:6D`. Il Raspberry antenna ha ricevuto accelerazione in g, velocità angolare in °/s e roll, pitch e yaw in gradi, a circa 10 Hz. Una prova di movimento ha mostrato variazioni degli angoli e ritorno del giroscopio vicino a zero a sensore fermo.

Con il cavo USB-C inserito, il collegamento BLE ha continuato a trasmettere a circa 10 Hz per i sette secondi visibili nel log, fino all'interruzione manuale. Il log conferma la ricezione via BLE con il cavo inserito. La ricarica e l'accensione automatica richiedono le prove qui sotto. Sul Raspberry con la porta USB già verificata tramite chiavetta, il sensore non ha aggiunto una voce a `lsusb`.

Il 4 dicembre 2026, dopo circa 20 ore dall'ultimo utilizzo con il cavo inserito, il Raspberry antenna ha ritrovato il sensore e ha letto 100% (4,25 V), firmware 10080.1.23. Il sensore era raggiungibile al momento del controllo. La prova non misura l'autonomia a batteria né verifica l'avvio da spento all'arrivo dell'alimentazione USB.

## 1. Preparare il Raspberry del rover

Esegui il collaudo con il rover fermo e la trazione disabilitata. Chiudi la connessione al sensore sul Lenovo, sulla base antenna o sul telefono. Accendi il sensore con il suo pulsante.

Controlla il Bluetooth e lo stato del filesystem:

```bash
bluetoothctl show
rfkill list bluetooth
findmnt -no SOURCE,FSTYPE,OPTIONS /
```

Con `overlayroot` attivo, l'installazione e i CSV possono sparire al riavvio anche se la root risulta `rw`. Per un'installazione persistente, applica la procedura del rover per disattivare temporaneamente l'overlay e verifica che la root sia montata direttamente in scrittura prima di installare. Sulla base antenna `apt` ha incontrato un errore nella generazione dell'initramfs con overlay attivo. Se `apt` fallisce, controlla `sudo dpkg --audit` prima di continuare con gli aggiornamenti.

## 2. Attivare BLE e trovare il sensore

```bash
sudo rfkill unblock bluetooth
bluetoothctl power on
sleep 3
bluetoothctl show | grep -E 'Powered:|PowerState:'
```

Se `power on` risponde `Busy` ma lo stato finale è `Powered: yes`, continua con la scansione. Se rimane spento, controlla `rfkill list bluetooth` e `systemctl status bluetooth --no-pager`.

```bash
bluetoothctl --timeout 20 scan le
```

Cerca `WT901BLE67` o il suo indirizzo. La scansione verifica che il sensore si annunci. La connessione dati viene aperta dall'applicazione.

## 3. Installare il client e leggere i dati

Il client Linux è un progetto di terze parti. Per la prova da terminale la dipendenza Python è Bleak. Se `bluetoothctl`, `git` o il supporto per `venv` mancano, installa i pacchetti necessari:

```bash
sudo apt install bluez git python3-venv
```

Scarica il client e prepara l'ambiente. Se hai già clonato il progetto, parti dal secondo comando.

```bash
git clone https://github.com/chenweidu666/APP-WT9011DCL-BT50-Linux.git ~/Documents/APP-WT9011DCL-BT50-Linux
cd ~/Documents/APP-WT9011DCL-BT50-Linux
python3 -m venv .venv
.venv/bin/python -m pip install bleak
.venv/bin/python -m wt9011.cli scan
```

Con il solo WitMotion da provare disponibile per la connessione, acquisisci un CSV con un nome univoco:

```bash
cd "$HOME/Documents/APP-WT9011DCL-BT50-Linux"
. .venv/bin/activate
csv="$HOME/Documents/witmotion-rover-$(date +%Y%m%d-%H%M%S).csv"
./run.sh cli stream --seconds 30 --csv "$csv" &&
wc -l "$csv" &&
tail -n 3 "$csv"
deactivate
```

Sul Raspberry del Rover, la prova del 4 dicembre 2026 con `./run.sh cli stream --seconds 10` si è collegata dopo tre disconnessioni iniziali e ha ricevuto i dati per 10 secondi, a circa 10 Hz. Il test con il client indipendente precede la prova del servizio Rover.

Lascia il sensore fermo, inclinalo lentamente e fermalo di nuovo. Il giroscopio deve reagire durante il movimento e tornare vicino a zero da fermo. Roll o pitch deve seguire l'inclinazione. Il collaudo sul rover si conclude quando la connessione, la risposta al movimento e le righe nel CSV sono state verificate sul rover. Questa è la verifica con il client indipendente. Prosegui con la sezione 5 per usare il sensore nel servizio Rover.

Per l'interfaccia grafica opzionale, da una sessione desktop installa `.venv/bin/python -m pip install -r requirements.txt` e avvia `.venv/bin/python -m wt9011.gui --addr FC:5B:C2:31:D2:6D`. Usa un solo client alla volta.

## 4. Provare ricarica e accensione

La scheda tecnica V251201 indica 20 ore di funzionamento, 100 mAh e circa due ore di ricarica. Una scheda precedente indica 8 ore e la pagina commerciale riporta 40 ore. Identifica la revisione del tuo esemplare e misura la durata alla frequenza d'uso prevista.

1. Per verificare la ricarica, parti con la batteria parzialmente scarica. Con il sensore acceso, annota la tensione o la percentuale prima di inserire il cavo. Il client offre il comando `.venv/bin/python -m wt9011.cli info`. Osserva anche il LED di carica.
2. Inserisci il cavo e ripeti l'acquisizione BLE. Dopo 15–30 minuti, ferma lo stream se è ancora aperto e rileggi lo stato batteria. Per confrontare la tensione nelle stesse condizioni puoi scollegare il cavo, aspettare brevemente e usare di nuovo `info`. Un aumento della carica, con dati BLE ricevuti durante il collegamento, verifica entrambe le funzioni.
3. Per simulare l'arrivo dell'alimentazione USB senza riavviare il Raspberry, scollega il cavo e spegni il sensore con una pressione lunga. Da sensore spento, controlla che una scansione non lo mostri come appena rilevato. Reinserisci il cavo nella porta del Raspberry già acceso, senza premere il pulsante. Cerca il sensore con una nuova scansione e prova a leggere i dati. Se non appare entro 20 secondi, premi il pulsante e ripeti la scansione come controllo.
4. Se l'unità si annuncia e trasmette senza premere il pulsante, annota che si avvia quando arriva alimentazione USB. La prova a freddo del rover resta distinta e va fatta quando è possibile spegnerlo e riaccenderlo. Se compare solo dopo la pressione, pianifica l'accensione manuale del sensore. Il manuale V251201 documenta l'accensione tramite pulsante e lo spegnimento dopo 24 ore senza connessione.

## 5. Avviare il client GitHub con il Rover

Il 4 dicembre 2026 il client GitHub sul Raspberry del Rover ha ricevuto i dati del WT9011DCL a circa 10 Hz. Il lettore BLE precedente del Rover si è fermato alla connessione. Il servizio `terminator-witmotion` usa ora `WitClient`, la classe che gestisce scansione, connessione e ricezione anche per `./run.sh cli stream`. Il servizio usa il checkout e la `.venv` già collaudati nella sezione 3. Conserva quella revisione del client.

Il processo di acquisizione pubblica l'ultimo campione in `/run/terminator-witmotion/sample.json`, con il timestamp di ricezione. La telemetria del Rover legge il file, applica la calibrazione della prua e tratta il campione come indisponibile dopo **0,5 s**. La scrittura atomica permette al Rover di leggere un campione completo anche mentre il client pubblica quello successivo.

### Installazione e avvio

Mantieni la trazione disabilitata. Chiudi il client di prova e ogni altra connessione BLE al WT9011DCL. Il vecchio sensore seriale può restare collegato. Accendi il WT9011DCL e verifica `Powered: yes` come nella sezione 2. Il servizio seleziona il sensore tramite l'indirizzo `FC:5B:C2:31:D2:6D`.

Esegui sul Raspberry con filesystem persistente scrivibile, dopo il pull dei file aggiornati:

```bash
cd /home/terminator/Documents &&
sudo systemctl stop terminator-rover.socket terminator-rover.service &&
sudo -u terminator env PYTHONPATH="$PWD/APP-WT9011DCL-BT50-Linux" \
  ./APP-WT9011DCL-BT50-Linux/.venv/bin/python -c 'from wt9011.client import WitClient; print("WitClient OK")' &&
sudo install -m 644 deploy/systemd/terminator-{rover,witmotion}.service /etc/systemd/system/ &&
sudo systemctl daemon-reload &&
sudo systemctl enable --now terminator-witmotion.service
```

Systemd avvia l'acquisizione al boot. Anche l'avvio di `terminator-rover.service` richiede l'avvio del servizio di acquisizione senza attendere la connessione BLE. Dopo un riavvio controlla che il Bluetooth sia acceso e che il sensore trasmetta.

### Controlli sul Rover

1. Verifica nel journal la ricerca del sensore, la connessione e gli eventuali errori.

   ```bash
   sudo journalctl -u terminator-witmotion.service -n 40 --no-pager
   ```

2. Leggi i campioni senza aprire un'altra connessione Bluetooth.

   ```bash
   cd /home/terminator/Documents
   sudo -u terminator /usr/bin/python3 -m modules.witmotion
   ```

   Verifica che `last_update` avanzi e che lo yaw cambi durante una rotazione. Spegni il sensore e verifica che gli angoli diventino indisponibili. Riaccendilo e verifica il ritorno dei campioni. Chiudi con **Ctrl+C**.

3. Avvia il servizio del Rover e controlla la risposta web.

   ```bash
   sudo systemctl start terminator-rover.socket terminator-rover.service
   curl -fsS --max-time 10 http://127.0.0.1:8080/healthz
   ```

Prima di lanciare nuovamente `./run.sh cli stream`, ferma `terminator-witmotion.service` per liberare il sensore. Riavvia l'acquisizione dopo la prova da terminale. Il test seriale del WT6061 si avvia con `/usr/bin/python3 -m modules.imu`.

## 6. Configurare la prua del Rover

Prima di configurare segno e offset, Autopilota mostra **DA CALIBRARE**, lo yaw grezzo e un punto azzurro sulla posizione GNSS. Il punto diventa una freccia quando arriva una prua valida. Per leggere lo yaw anche da terminale, esegui `/usr/bin/python3 -m modules.witmotion` da `/home/terminator/Documents` con il servizio di acquisizione attivo.

1. Verifica nell'app WitMotion che il sensore usi la fusione a **9 assi** e completa la calibrazione magnetica sui tre assi. Conserva l'uscita standard accelerazione, giroscopio e angoli a circa 10 Hz. Calibra lontano da ferro e sorgenti magnetiche, poi monta il sensore rigidamente. Il manuale indica almeno 20 cm dalle sorgenti di interferenza. Verifica la stabilità nella posizione finale, con l'elettronica accesa e con il cavo USB-C nella posizione prevista. [Manuale V251201](https://device.report/manual/19281043)
2. Confronta lo yaw grezzo con due direzioni note del muso, preferibilmente a circa 90° l'una dall'altra. Usa una prua di riferimento rispetto al **nord vero**, per esempio la direzione di un rettilineo misurata con il GNSS RTK. Scegli il segno `+1` se lo yaw aumenta durante una rotazione oraria e `-1` se diminuisce, tenendo conto del passaggio da +180° a −180°.
3. Calcola `offset = prua_vera_di_riferimento - segno × yaw_grezzo`. L'offset include il montaggio e la correzione rispetto al nord vero. Verifica il risultato su altre direzioni, incluso il passaggio 359°–0°. Se l'errore cambia molto con l'orientamento o con l'elettronica accesa, correggi il montaggio e ripeti la calibrazione prima della guida.
4. Aggiungi al file `/home/terminator/.config/terminator/rover-01.env` queste due righe con i valori misurati. I segnaposto vanno sostituiti.

```ini
WITMOTION_HEADING_SIGN=SEGNO_MISURATO
WITMOTION_HEADING_OFFSET_DEG=OFFSET_MISURATO
```

Per sostituire l'indirizzo predefinito, usa `WITMOTION_BLE_ADDRESS` nello stesso file e riavvia `terminator-witmotion.service`. Per applicare segno e offset, riavvia il servizio Rover:

```bash
sudo systemctl start terminator-rover.socket
sudo systemctl restart terminator-rover.service
curl -fsS --max-time 10 http://127.0.0.1:8080/healthz
sudo journalctl -u terminator-rover.service -n 40 --no-pager
```

## 7. Collaudare le pagine e la riproduzione

- Con la trazione disabilitata, apri **Autopilota** sul Rover e sull'HP. Controlla la prua e l'assetto. Spegni il WitMotion e verifica che la prua scompaia anche se la vecchia IMU è collegata. Riaccendilo e verifica il ritorno della lettura.
- Apri **Riproduzione** e carica una traccia con il geofence corretto. Con FIX RTK e RTCM validi, verifica che l'anteprima indichi **Bussola WT9011DCL** anche da fermo. Spegni il sensore e verifica il motivo di blocco. Ripeti dopo un riavvio a freddo del Raspberry.
- Per la prova con trazione segui i prerequisiti della [riproduzione supervisionata](riproduzione-traccia.md#prova-dalla-pagina-riproduzione-dellhp). Esegui prima la misura GNSS in rettilineo, con comandi manuali. Alla fine della misura in rettilineo il Rover verifica che la prua misurata dalla bussola differisca al massimo di 15° dal riferimento GNSS. Usa una traccia breve in area libera e tieni pronto l'arresto fisico. Controlla il JSONL della corsa per la sorgente della prua e per il motivo di eventuale arresto.
- La soglia di freschezza della bussola durante la guida web è 0,5 s. Verifica il blocco con sensore spento durante la validazione a Rover fermo. Il test software di perdita dati durante la guida si esegue con motori simulati.

### Riferimenti

- [Client Linux e istruzioni](https://github.com/chenweidu666/APP-WT9011DCL-BT50-Linux)
- [Manuale WitMotion V251201, sezioni 2.6 e 3.1](https://device.report/manual/19281043)
- [Scheda tecnica WitMotion v23-0608](https://www.sensor-test.de/assets/Fairs/2025/ProductNews/PDFs/WT9011DCL-Datasheet.pdf#page=6)
- [Pagina prodotto WitMotion](https://witmotion-sensor.com/products/wt9011dcl-bluetooth5-0-compact-size-accelerometer-inclinometer-sensor)
