# Trazione, arresto e alimentazione

## Cablaggio dei motori

| Lato | GPIO BCM | Pin fisico Raspberry Pi |
| --- | --- | --- |
| Sinistro | 22 | 15 |
| Destro | 19 | 35 |

Il driver del Rover applica questo mapping ai comandi ricevuti dalla Plancia HP e da Autopilota. La guida da terminale usa lo stesso driver. Il test motori e la guida opzionale del registratore GPS usano la stessa coppia di pin. [Driver motori](../../modules/motor.py) · [Schema a 40 pin](../../README_boyz-terminator-main.md#schema-del-connettore-a-40-pin)

Con il sinistro su GPIO18, l'operatore aveva osservato interruzioni cicliche del moto. Dopo lo spostamento su GPIO22, ha riportato molti meno scatti nel radiocomando da terminale.

## Trazione differenziale

Il Cytron MDDS30 comanda i due lati. Le prove del 23 novembre forniscono un profilo sperimentale in avanti con campioni al **30%** e al **50%**. La carreggiata di **0,68 m** proviene dal modello e va verificata sul mezzo. I coefficienti della vecchia IMU usati in quelle prove si conservano come storico. [Calibrazione motori e tracce](../calibrazione-motori-e-tracce.md)

1. A veicolo spento, controlla fissaggio delle ruote, assenza di slittamento sul cerchione e carreggiata misurata. Registra configurazione, carico e fondo.
2. Dopo le verifiche di arresto, usa la procedura di calibrazione motori già documentata per misurare velocità e deriva in un rettilineo con FIX valido, in area controllata e senza apparato di taglio. Ripeti le misure comparabili su un fondo rappresentativo. Conserva le tracce originali e i CSV dell'analisi.
3. Confronta i risultati con `profilo_guida.json`. Mantieni separati eventuali dati di retromarcia e quelli di marcia avanti. Aggiorna il profilo dopo aver verificato le misure e i limiti del collaudo.

## Arresto e riarmo

Prima di qualunque prova dinamica, controlla il pulsante fisico, l'accessibilità dell'arresto e il comportamento al rilascio o al riarmo. Usa un'area chiusa, scollega l'apparato di taglio e tieni l'arresto fisico a portata dell'operatore. Esegui le verifiche dinamiche secondo la procedura di [riproduzione supervisionata](../riproduzione-traccia.md).

Registra separatamente arresto fisico, stop web e perdita della presenza dell'operatore. Per ciascuno raccogli velocità iniziale, ritardo osservato, distanza percorsa fino all'arresto e comportamento al riarmo. Il comando PWM e il dato GNSS campionato sono evidenze diagnostiche. Per misurare la distanza fisica usa un riferimento a terra e una registrazione con risoluzione temporale adeguata. Confronta il risultato con il margine del geofence sul fondo di prova. [Esito delle prove precedenti](../calibrazione-motori-e-tracce.md#misure-con-le-ruote-riparate)

## Alimentazione e riavvio

Un episodio di sottotensione del Raspberry è riportato nel [resoconto delle prove](../codice-0-inizio-dicembre.md). Identifica batteria, convertitori e modalità di alimentazione effettive del Pi e delle periferiche. Con trazione disabilitata, controlla i log con le utenze alimentate e dopo un riavvio. Verifica il ritorno di Bluetooth, acquisizione WT9011DCL, GNSS e video. La misura elettrica sui circuiti va eseguita da chi conosce il cablaggio e può usare punti di misura protetti.

| Prova | Fondo e carico | Misura di riferimento | Risultato misurato | Esito e log |
| --- | --- | --- | --- | --- |
| Carreggiata reale |  |  |  |  |
| Velocità e deriva |  |  |  |  |
| Arresto fisico |  |  |  |  |
| Stop web |  |  |  |  |
| Watchdog |  |  |  |  |
| Alimentazione e riavvio |  |  |  |  |
