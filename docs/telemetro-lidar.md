# Telemetro LiDAR dal vivo e centraggio corsia

La pagina `/telemetro.html` del servizio Rover usa il COIN-D6 in sola lettura. Puoi aprirla direttamente tramite Tailscale Serve o usare il collegamento **Telemetro LiDAR** in Riproduzione sull'HP. La pagina non richiede una missione né una connessione di guida. Aprire il servizio web può attivare il servizio del Rover tramite il socket di sistema.

## Prima misura

1. Tieni il Rover fermo, con trazione disabilitata. Chiudi il vecchio programma diagnostico `tests/test_lidar.py` sulla porta 8085 che usa la stessa seriale. Verifica che il palo intersechi il piano di scansione, circa 74 cm dal terreno.
2. Allinea un palo con la prua. Controlla che il punto compaia nel settore verde e che la lettura corrisponda alla distanza orizzontale misurata dall'asse del sensore alla superficie del palo. Ripeti cambiando distanza. Il valore frontale è il ritorno più vicino nel settore e nella scala scelti. Può appartenere a un altro oggetto.
3. Per misurare due pali scegli una scala che li comprenda entrambi. Tocca il ritorno A per fermare l'immagine, poi il ritorno B. A e B sono distanze dal sensore. A ↔ B è la distanza piana tra i due ritorni. Azzera conserva l'immagine ferma, Riprendi vista torna alle misure live.
4. Ripeti su più scansioni e annota eventuali punti intermittenti. Controlla il verso destra/sinistra e lo zero con un riferimento fisico. I ritorni sono sulle superfici, non sugli assi dei pali.

## Riferimenti del vigneto

L'operatore indica 4,80 m tra pali di ferro consecutivi, con tre piante intermedie e una pianta in corrispondenza del palo per ciascun tratto. L'interfaccia confronta la misura con 4,80 m senza correggerla né presumere che i punti siano pali. La spaziatura effettiva delle singole piante resta da verificare. La quota della persona e la corrispondenza tra immagine e raggi non sono state determinate.

## Centraggio corsia in osservazione

Apri il telemetro in una finestra visibile anche durante Riproduzione. Attiva **Centraggio corsia**. Il browser stima i filari verdi e la mezzeria gialla tratteggiata. La linea bianca indica la prua e il segmento arancione indica lo scarto laterale. Il calcolo usa la qualità minima selezionata. Raggio e settore frontale non cambiano la stima.

Lo scarto in metri è (distanza SX − distanza DX) / 2. Un valore positivo indica il LiDAR a destra della mezzeria. L'angolo positivo indica la prua orientata a destra rispetto ai filari. Verifica a Rover fermo le due distanze perpendicolari con un metro e controlla la posizione del sensore rispetto all'asse del telaio. La misura riguarda il centro del LiDAR. La guida resta indipendente.

Il modello cerca segmenti locali entro 6 m avanti e indietro, tra 0,45 e 2,65 m per lato. Confronta ipotesi ricavate da coppie di punti, con tolleranza laterale di 15 cm e un voto per fascia di 40 cm. Richiede almeno tre fasce per lato su almeno 2 m, con direzioni concordi entro 7°. Stima quindi due rette parallele ai minimi quadrati. Scarta larghezze fuori da 2,20–3,80 m e dispersioni quadratiche medie superiori a 11 cm per lato. Questi limiti sono sperimentali. I 3 m tra filari e i 4,80 m tra pali sono indicativi.

Un supporto buono richiede almeno cinque fasce su 3 m per lato e dispersione inferiore a 7 cm. Anche una stima con buon supporto può risentire di vegetazione, ostacoli o svolte. Il trattino indica stima assente. Nessun valore precedente viene riutilizzato.

**Salva CSV** esporta fino a 18.000 campioni recenti in memoria nella scheda, con ora UTC di ricezione del browser, misure, supporto o motivo di scarto e filtro qualità. Salva prima di ricaricare o chiudere. Vista ferma, scheda nascosta, funzione disattivata e perdita del collegamento interrompono la raccolta. La registrazione originale sul Rover resta invariata.

### Fase 7.3.6 · Confronto con la traccia RTK

Tieni il telemetro visibile accanto a Riproduzione sull'HP. Il confronto compare durante la guida sulla traccia anche se la registrazione video è disattivata. Il servizio legge la posizione dell'antenna usata dalla guida e la proietta sulla normale destra del segmento alla progressiva corrente. Usa il ramo attivo anche se un altro filare è vicino. La misura di guida originale è una distanza senza segno e rimane invariata.

Entrambi gli scarti sono positivi verso destra nel senso di percorrenza. Se il LiDAR è 10 cm a destra della mezzeria e l'antenna 3 cm a sinistra della traccia, **LiDAR − RTK** vale +13 cm. Con riferimenti allineati e sensori coincidenti questo indica una traccia a destra del centro. Montaggio dei sensori, orientamento, vegetazione e tempi diversi possono contribuire alla differenza. Il valore non misura da solo la precisione RTK.

Il telemetro associa a ogni risposta l'ultimo FIX di guida entro 300 ms e nel limite della sessione. I punti LiDAR coprono gli ultimi 150 ms. L'abbinamento è approssimativo. Il confronto si sospende fuori traccia, durante manovre e recuperi, con prua oltre 35° dalla traccia o se il modulo della proiezione differisce di oltre 3 cm dalla distanza usata dalla guida. La differenza resta vuota anche senza corsia o se le direzioni di traccia e filari differiscono di oltre 10°. Le soglie sono sperimentali e valgono solo per la visualizzazione.

Il CSV aggiunge `rtk_dx_m`, `lidar_meno_rtk_m`, `eta_fix_ms`, `progressiva_m` e `confronto`. I campi mancanti restano vuoti. Per una prima verifica scegli un tratto rettilineo e controlla il supporto LiDAR e la continuità del FIX. Le verifiche locali usano dati simulati. Resta da controllare il confronto sul Rover.

### Verifiche locali

Esegui `node tests/test_telemetro_lane.cjs` per i casi sintetici. Passa uno o più percorsi JSONL per simulare il campionamento a 5 Hz con finestre di 150 ms. Il test scrive un CSV per cartella in `Visione/risultati`. Sui segmenti A–D del 17 dicembre 2026 la stima era disponibile in 1.769 finestre su 2.478. La precisione assoluta richiede ancora una prova sul campo.

## Dati e limiti

`GET /api/lidar/live` restituisce angoli in gradi rispetto alla prua, distanze in millimetri, qualità grezza e anzianità in millisecondi. L'anteprima conserva l'ultimo campione per settore di mezzo grado nei 150 ms precedenti e scarta distanze fino a 80 mm. Non è una scansione istantanea. Il browser sospende le richieste a vista ferma o scheda nascosta e scarta dati in ritardo. In caso di assenza di punti, controlla scala, qualità, altezza e riflettività del bersaglio. Un oggetto basso può restare invisibile.

Un lettore condiviso apre `ROVER_LIDAR_PORT` (predefinita `/dev/ttyUSB0`) a 230400 baud quando serve. La registrazione riceve tutti i campioni senza filtro grafico e conserva il formato JSONL. Senza registrazione il lettore rilascia la porta circa due secondi dopo l'ultima richiesta. Più schede usano lo stesso lettore. Nessuna funzione di identificazione, fusione con la camera o arresto è attiva nel telemetro.

Verifica senza hardware con `python -m unittest discover -s tests -p test_lidar_live.py`.

## Avvio automatico sul Raspberry

Con il Rover fermo, il socket del Rover già installato e Tailscale autenticato, dalla cartella del repository esegui una volta sul filesystem persistente:

```bash
bash deploy/systemd/install-telemetro.sh
```

L'installazione abilita Tailscale, il socket del Rover e `terminator-telemetro.service`. Ripeti l'installazione se cambia il file dell'unità. La configurazione è riservata alla tailnet. L'unità gestisce soltanto i due percorsi HTTPS sulla porta 443 elencati sopra. Prima di installarla verifica che siano disponibili o già assegnati al telemetro. La configurazione degli altri percorsi, inclusi WebRTC su 8443, video e controllo, rimane invariata.

[Serve in background](https://tailscale.com/docs/reference/tailscale-cli/serve#effects-of-rebooting-and-restarting) conserva i percorsi ai riavvii. Il servizio systemd li riapplica al boot e riprova dopo 30 secondi in caso di errore. Lo stato atteso è `active (exited)`. Il socket avvia il server su richiesta. Il browser apre il flusso di misure quando visualizzi il telemetro. L'installazione non avvia una registrazione né una missione.

Per diagnosticare un errore:

```bash
systemctl status terminator-telemetro.service --no-pager
sudo journalctl -u terminator-telemetro.service -b -n 20 --no-pager
sudo tailscale serve status
curl -fsSI http://127.0.0.1:8080/telemetro.html
```

Per rimuovere soltanto l'automazione e i due percorsi:

```bash
sudo systemctl disable --now terminator-telemetro.service
sudo tailscale serve --https=443 --set-path=/telemetro.html off
sudo tailscale serve --https=443 --set-path=/api/lidar/live off
```
