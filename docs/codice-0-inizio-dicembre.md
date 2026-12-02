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
