# Codice 0 di inizio dicembre

**Il primo codice che ha funzionato per la guida autonoma. La prima prova ad anello completata.**

## Prova sul Rover

- **Quando** · mercoledì **2 dicembre 2026, pomeriggio**, ora italiana (CET, UTC+01:00). L'ora esatta del giro non è stata annotata.
- **Modalità** · Riproduzione supervisionata avviata dalla pagina dell'HP. Il Raspberry controllava il Rover.
- **Esito riferito dall'operatore** · il Rover ha chiuso all'incirca il primo giro ad anello. Restano da misurare la coincidenza tra partenza e arrivo, l'errore laterale e la ripetibilità. Durante il giro la sterzata è sembrata troppo dolce.
- **Ritorno al manuale** · l'operatore ha poi individuato la sicura fisica dei motori ancora inserita. L'assenza di movimento al comando manuale non costituisce una conferma di un guasto software.
- **Dati del singolo giro** · nome esatto della missione, log completo e commit in esecuzione sui dispositivi non sono stati rilevati durante la prova.

## Versioni di riferimento

Questi push su `main` risultano dal reflog locale. Gli orari sono del **2 dicembre 2026, CET**.

| Versione disponibile | HP | Rover |
| --- | --- | --- |
| Prima del resoconto del giro | `94a366e8b1b1b01f8af096b2a28fbd14c8ffeb2f` · **12:28:22** | `d162b15dcfa07b5ebac1b0cb3b7e00c355b4dbaf` · **12:28:19** |
| Riferimento pubblicato del **Codice 0**, aggiornato dopo la prova | `728401aded98638934cdfd0569dff271e9a5a57d` · **14:42:19** | `38f36626b2c010d57d4f5f23e3310bddd1a41cb2` · **14:42:19** |

La coppia delle **14:42:19** è il riferimento Git da citare nelle prossime chat. È successiva al resoconto del giro e comprende interventi nati da quella prova. I commit delle **12:28** identificano la coppia disponibile prima del resoconto. L'installazione di quella coppia durante il giro resta da confermare.

## Cosa comprende il riferimento pubblicato

- Riproduzione dall'HP con archivio, editor delle tracce, geofence verificato a bordo, avvio supervisionato, pausa con **Spazio**, ripresa dall'ultimo avanzamento confermato e Vista di guida.
- Pure Pursuit sul Raspberry, orientamento ricavato dai FIX GNSS dopo la misura iniziale, look-ahead adattivo e velocità richiesta ricavata dalla registrazione quando disponibile. Dopo il giro è stato aggiunto il guadagno di sterzata **1,2** sulla traccia. L'effetto di questo guadagno resta da verificare in campo.
- Manuale a gradini. Un tocco imposta subito il valore richiesto. Il Rover aspetta **0,3 s** dall'ultimo cambio e applica una rampa di **1 s**. **STOP** interrompe il comando e applica subito il neutro.
- Il profilo di riferimento ha un tetto del **50% PWM** per ruota, limite comandato di **0,50 m/s** e margine dal geofence di **2 m**. La rotazione automatica sul posto richiede un riferimento di orientamento osservabile da fermo.

Procedure, limiti e file sono nella [guida Riproduzione](riproduzione-traccia.md) e nella [guida di calibrazione motori](calibrazione-motori-e-tracce.md).

## Versioni Rover pubblicate dopo il Codice 0

| Push del 2 dicembre 2026, CET | Commit Rover | Modifiche |
| --- | --- | --- |
| **15:21:57** | `45901ca` | L'apertura di `/automatico.html` sul Raspberry richiede lo stop di Riproduzione e attende il rilascio della trazione. La sicura fisica mantiene la precedenza. |
| **15:36:41** | `1692a35` | Rimossi i tetti fissi di 4 minuti per la traccia e 6 minuti con raccordo. Il tempo della corsa si calcola ancora dalla geometria e dalla crociera. |
| **16:09:42** | `999bb722cae000aca56f74ff3145bbca69eeaa21` | Look-ahead nominale di 3 m, watchdog della teleoperazione a 2,6 s, recupero in curva con trazione anche sulla ruota interna e log JSONL separati. |

Il commit Rover delle **16:09:42** è stato verificato con **62 test senza hardware**. L'anticipo della sterzata e il recupero sul terreno restano da verificare. [Guida Riproduzione](riproduzione-traccia.md)

## Punto di ripresa per il 3 dicembre 2026

Il riferimento della prima prova rimane la coppia delle 14:42:19 del 2 dicembre. Il lavoro per la nuova web app parte dalle versioni successive, documentate qui e nella [guida Hub](https://github.com/st3oleg/HP-linux/blob/main/docs/hub-dispositivi.md#punto-di-ripresa-per-la-web-app).

- **Rover** · Dopo l'aggiornamento della guida in `a539b62`, la soglia per aggiornare la direzione GNSS è scesa da 30 a 10 cm tra il nuovo FIX e quello usato per la stima precedente. La misura iniziale resta GNSS in rettilineo. Il Pure Pursuit ricalcola il bersaglio a ogni ciclo con l'ultima direzione disponibile. Verifica senza hardware della soglia a 10 cm, 61 test passati. La stabilità a bassa velocità e l'anticipo della svolta restano da misurare sul Rover.
- **HP** · `f1ac491` introduce il passaggio da Gestione alla plancia Riproduzione. Gestione sceglie o modifica traccia e geofence. La plancia raccoglie mappa, vista 3D, PWM e comandi WASD, validazioni e stato. Il browser usa il WebSocket del Rover. Il Raspberry Rover esegue la guida e i controlli d'arresto.
- **Antenna** · RTCM su TCP 5000 e stato Base su HTTP 8080 appartengono a due flussi distinti. La presenza della Base nell'Hub segnala che l'Hub la raggiunge. Per il requisito di guida conta l'età delle correzioni ricevute dal Rover. La [guida Antenna](https://github.com/st3oleg/boyz-antenna/blob/main/README.md) conserva anche le priorità Wi-Fi e la verifica della persistenza con overlayroot.

### Dati da raccogliere per la prossima prova

- Conserva il JSON della missione, il JSONL della singola riproduzione, l'ora e i commit installati. Il log separato in `replay-runs/` mette in relazione FIX, direzione, look-ahead, bersaglio, errore laterale, curvatura, recupero, PWM SX/DX e motivo dell'arresto. Annota se il problema avviene sulla traccia o sul raccordo e dove entra in curva. Usa un percorso persistente per i log se il Raspberry usa overlayroot.
- Lo Scatter riportato dall'operatore a Rover fermo aveva il 50% dei punti entro 1 cm e il 96% entro 2 cm. La misura descrive la ripetibilità della posizione. Per la direzione a 10 cm serve osservare i FIX e la traiettoria in marcia, soprattutto nelle curve lente.
- Durante la calibrazione sono state nominate quattro registrazioni, `cal_50_avanti`, `cal_50_indietro`, `cal_90_avanti` e `cal_90_indietro`. L'operatore ha osservato che talvolta si ferma la ruota sinistra. Il PWM nel log rappresenta il comando al driver. Controlla se è arrivato a zero o è rimasto attivo e confronta l'ora con gli eventi del kernel. In una prova è comparso `Undervoltage detected!` sul Raspberry.
- Distingui la teleoperazione, con watchdog da 2,6 s, dalla riproduzione automatica dall'HP, con risposta di presenza entro 0,8 s e watchdog da 2 s. La schermata può perdere il primo piano durante la riproduzione finché arrivano risposte valide. **Spazio** mette in pausa, **Riprendi traccia** ricalcola l'ingresso e **STOP** o **Esc** termina.

Per tabelle, parametri correnti e procedura da terminale, vedi [Riproduzione traccia](riproduzione-traccia.md).
