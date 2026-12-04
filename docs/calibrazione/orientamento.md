# WT9011DCL — Magnetometro e prua del Rover

## Punto di partenza

Nel log iniziale del 4 dicembre 2026, `last_update` avanza e lo yaw nella stessa posa resta fra circa **−11,89° e −11,88°**. Questo conferma la ricezione e la stabilità durante il breve campione. Per quella posa non era disponibile una prua di riferimento. `heading_deg: None` indica che la prua corretta è indisponibile.

Montaggio riferito dall'operatore. Sensore al centro del Rover, USB verso il retro e pulsante verso l'alto. Segna o fotografa il verso prima di rimuoverlo. Dopo il rimontaggio, mantieni anche il cavo nella posizione d'uso.

## Calibrare il magnetometro

1. Ferma il Rover e disabilita la trazione. Libera il sensore dal supporto per ruotarlo sui tre assi. Esegui le rotazioni sul solo sensore e lontano da ferro, magneti e sorgenti di disturbo.
2. Ferma temporaneamente l'acquisizione del Rover con `sudo systemctl stop terminator-witmotion.service`. Apri l'app WitMotion sul Lenovo o sul telefono, collega il WT9011DCL e controlla che il firmware sia impostato su **9 assi**, con fusione del magnetometro.
3. Dall'app avvia **Magnetic calibration**. Ruota lentamente il sensore intorno agli assi X, Y e Z secondo la guida dell'app. Concludi con **Finish Calibration**. Nella versione Windows che mostra la finestra dei risultati, scegli il modello di correzione, premi **Write to parameters** e verifica i valori con **Read Parameters**. [Manuale WitMotion, calibrazione magnetica e modalità 9 assi](https://device.report/manual/19281043)
4. Chiudi la connessione dell'app, rimonta il sensore nel verso segnato e riavvia l'acquisizione con `sudo systemctl start terminator-witmotion.service`.

## Misurare segno e offset sul mezzo

Da fermo, con il sensore nel montaggio definitivo e l'elettronica accesa, leggi lo yaw dal servizio:

```bash
cd /home/terminator/Documents
/usr/bin/python3 -m modules.witmotion
```

Allinea il muso a due direzioni note distanti idealmente circa 90°. Ricava la prua rispetto al **nord vero** da un allineamento riconoscibile e misurato, per esempio due punti RTK lungo un riferimento rettilineo. Registra alcuni campioni a Rover fermo in ogni posa. Usa altre direzioni per verificare la calibrazione, senza riutilizzarle per ricavare l'offset.

| Posa | Riferimento sul terreno | Prua vera ° | Yaw grezzo ° | Prua calcolata ° | Errore angolare ° |
| --- | --- | --- | --- | --- | --- |
| A |  |  |  |  |  |
| B |  |  |  |  |  |
| Verifica C |  |  |  |  |  |
| Verifica D |  |  |  |  |  |

Con incrementi circolari riportati tra −180° e +180°, usa segno **+1** se lo yaw e la prua aumentano nello stesso verso, **−1** se aumentano in versi opposti. Calcola `offset = prua_vera - segno × yaw_grezzo` nelle due pose. Gli offset devono risultare coerenti tenendo conto del passaggio circolare. Verifica le pose C e D e, tornando alla posa A, controlla il ritorno alla stessa direzione. Se l'errore varia molto da posa a posa o con le utenze di bordo, verifica i disturbi e il montaggio prima di usare la bussola per la guida.

Salva i valori misurati in `/home/terminator/.config/terminator/rover-01.env` come `WITMOTION_HEADING_SIGN` e `WITMOTION_HEADING_OFFSET_DEG`. Riavvia `terminator-rover.service` e confronta la freccia di Autopilota con il muso. La misura GNSS richiesta da Riproduzione rimane un controllo indipendente prima della partenza. [Guida del Rover](../witmotion-wt9011dcl-raspberry.md#6-configurare-la-prua-del-rover)

## Taratura provvisoria del 4 dicembre 2026

Il registro `AXIS6` ha restituito `0`, che corrisponde alla modalità 9 assi. L'operatore ha eseguito la calibrazione magnetica sul Lenovo, ha selezionato il modello **Nine parameters** e ha confermato la scrittura dopo la rilettura. Il sensore è stato rimontato con USB verso il retro e pulsante verso l'alto.

| Riferimento nell'archivio HP | Campioni RTK FIX usati per lo yaw | Lunghezza m | Prua GNSS ° | Yaw grezzo mediano ° | Offset per segno −1 ° |
| --- | ---: | ---: | ---: | ---: | ---: |
| `calibrazione_prua_A_B_1796393921_026954cd.json` | 62 durante la marcia | 13,11 | 291,13 | 74,58 | +5,72 |
| `calibrazione_prua_C_D_1796394948_30c9682c.json` | 23 nel tratto scelto | 12,29 | 192,99 | 169,52 | +2,51 |

Per A→B la prua è quella della retta tra i due estremi della traccia. Per C→D si usa il tratto più regolare selezionato tra i 185 FIX, con scarto massimo dalla retta di circa 6 cm. La prua GNSS diminuisce mentre lo yaw aumenta, da cui il segno **−1**. La media dei due offset è **+4,1°**, con uno scarto di **3,2°** tra le stime. Le due tracce stimano la direzione dello spostamento. L'orientamento del muso va verificato anche da fermo su un riferimento indipendente.

Usa questi valori per la prima prova della freccia in Autopilota. Modifica solo le due righe interessate in `/home/terminator/.config/terminator/rover-01.env`.

```ini
WITMOTION_HEADING_SIGN=-1
WITMOTION_HEADING_OFFSET_DEG=4.1
```

Con il Rover fermo e la trazione disabilitata, riavvia `terminator-rover.service` e apri Autopilota. Il primo confronto si fa con il muso su un terzo allineamento noto rispetto al nord vero. Annota prua del riferimento, prua mostrata e scarto angolare. Ripeti in un altro verso, possibilmente opposto, e dopo un riavvio a freddo. Controlla se l'errore cambia con il cablaggio e le utenze accese. Se varia con la direzione, verifica i disturbi del montaggio prima di correggere ancora l'offset. Conserva queste verifiche nel registro prima della prova di guida autonoma.

## Sensore seriale precedente

Il WT6061 può restare collegato. Per verificare il lettore storico, esegui `/usr/bin/python3 -m modules.imu` da `/home/terminator/Documents` e controlla che gli angoli varino quando il sensore viene inclinato. I valori iniziali a zero possono comparire anche senza campioni. Conserva separati i parametri del WT6061 e quelli del WT9011DCL.
