# Calibrazione e collaudo del Rover Terminator

Inventario e stato al 4 dicembre 2026. Usa queste schede per registrare i valori misurati sul Rover e ripetere le verifiche dopo modifiche al montaggio, all'alimentazione o alla configurazione.

## Sensori e apparati documentati

| Componente | Evidenza disponibile | Prossima misura o verifica |
| --- | --- | --- |
| WT9011DCL BLE | Campioni ricevuti sul Rover, modalità 9 assi confermata e calibrazione magnetica eseguita sul Lenovo. Le tracce A→B e C→D danno segno −1 e offset provvisorio +4,1°. | Verifica da fermo su allineamenti indipendenti e dopo riavvio. [Scheda orientamento](orientamento.md#taratura-provvisoria-del-4-dicembre-2026) |
| WT6061 seriale | Collegamento mantenuto. Il lettore seriale originale è disponibile per diagnosi e per il percorso storico da terminale. | Facoltativo. Confermare la lettura seriale se serve ancora per il controllore storico. [Scheda orientamento](orientamento.md) |
| GNSS Rover LC29H-DA e Base LC29H-BS | RTCM e RTK FIX osservati. La plancia ha mostrato il FIX sul Rover. | Scarto su un punto noto, stabilità del FIX, ripetibilità dopo riavvio e posizione di riferimento della Base. [Scheda GNSS](gnss-rtk.md) |
| Due webcam USB EMEET C960 | Video in regia e livelli immagine applicabili. | Identità di ogni camera, montaggio, campo visivo, latenza e geometria se usate per misure. [Scheda percezione](camere-lidar.md) |
| Camera CSI OV5647 su supporto regolabile | Modello e supporto riferiti. Il server dispone del flusso CSI. | Fissare e misurare la posa, controllare resa alla luce diurna e campo visivo. [Scheda percezione](camere-lidar.md) |
| LiDAR COIN-D6 | Configurazione riferita e test 2D separato nel repository. Altezza del piano riferita intorno a 74 cm. | Confermare montaggio e porta, misurare distanza e allineamento e rilevare le zone cieche. [Scheda percezione](camere-lidar.md) |
| Trazione differenziale con Cytron MDDS30 | Profilo sperimentale in avanti con misure al 30% e al 50%. | Carreggiata reale, ripetibilità su fondo rappresentativo, deriva, distanza di arresto e verifica separata della retromarcia se necessaria. [Scheda trazione](trazione-sicurezza.md) |
| Arresto fisico, E-STOP web e watchdog | Prove del pulsante riferite e controlli software presenti. | Misurare il comportamento dei tre arresti e l'eventuale riarmo in condizioni controllate. [Scheda trazione](trazione-sicurezza.md) |
| Raspberry Pi 4 e alimentazione di bordo | Servizi attivi e un episodio di sottotensione documentato. | Verificare alimentazione e riavvio con le utenze accese. Identificare i componenti dell'alimentazione sul mezzo. [Scheda trazione](trazione-sicurezza.md) |
| Geofence e supervisione da HP | Geofence verificato da software e riproduzione supervisionata disponibile. | Verificare sul campo il perimetro, il riferimento GNSS, gli ingombri e il margine di arresto. [Scheda GNSS](gnss-rtk.md) |

## Lavori futuri

- **Encoder ruota.** Disponibili a magazzino secondo l'inventario precedente. Confermare disponibilità e montaggio. Preparare la calibrazione di conteggi per giro, sviluppo effettivo della ruota, direzione e slittamento dopo l'installazione.
- **Protezione ostacoli indipendente.** L'integrazione di camere e LiDAR nella guida e la copertura degli ostacoli bassi richiedono progettazione e validazione dedicata. [Analisi di visione e LiDAR](../gap-visione-lidar-fusione.md)
- **Telemetria batteria e BMS.** Identificare l'hardware di alimentazione effettivamente installato e gli eventuali dati accessibili. Il software Rover documentato non espone una misura calibrata di tensione e corrente della batteria di trazione.
- **Apparato di taglio.** Trattarlo come progetto separato con protezioni e interblocchi da verificare. Tenerlo fuori da queste prove. [Specifiche di sicurezza](../specifica-e-piano.md)

## Ordine di lavoro

1. Identifica i componenti installati e controlla i presupposti dell'arresto fisico prima di qualunque prova in movimento.
2. Calibra il magnetometro, rimonta il WT9011DCL nella stessa orientazione e misura la prua. In parallelo puoi verificare il GNSS da fermo.
3. Raccogli immagini e scansioni LiDAR da fermo. Misura i campi visivi e le zone cieche.
4. Completa le prove supervisionate di trazione, arresto e margine dal geofence. Conserva gli esiti prima del successivo collaudo di riproduzione.

Per ogni prova annota data, operatore, commit, assetto del montaggio, condizioni del terreno o della luce, riferimento usato, misura con unità ed esito. Conserva il file originale dei dati o il log insieme ai parametri risultanti. Registra come **da verificare** le prove per cui manca un riferimento indipendente.


## Navigazione per l’IA

Scegli una scheda in base al sottosistema. Per il magnetometro e la prua apri [orientamento.md](orientamento.md). Per i dati motori e il profilo PWM apri anche [Calibrazione motori e tracce](../calibrazione-motori-e-tracce.md).

[Indice della cartella superiore](../README_boyz-terminator-main-docs.md).

## Inventario della cartella

### File

- [camere-lidar.md](camere-lidar.md)
- [gnss-rtk.md](gnss-rtk.md)
- [orientamento.md](orientamento.md)
- [trazione-sicurezza.md](trazione-sicurezza.md)
