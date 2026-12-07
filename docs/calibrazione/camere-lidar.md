# Camere e LiDAR

Esegui le prime misure con il Rover fermo e la trazione disabilitata. Usa un bersaglio di dimensioni note e riferimenti a terra misurati. Identifica davanti e dietro rispetto al muso del Rover.

## Camere EMEET e CSI

Le due EMEET USB sono visibili in regia e dispongono di preset immagine. L'OV5647 CSI è riferita su supporto regolabile. I preset regolano l'immagine visualizzata. Per misurare posizioni o distanze dall'immagine serve anche la calibrazione geometrica. [Guida video](../video-telemetria-e-rete.md)

1. Identifica le due USB dalla vista reale e associa il flusso alla posizione fisica. Registra modello, porta, risoluzione e frequenza. Fissa la posa CSI prima di calibrare la geometria.
2. Posiziona un bersaglio visibile davanti e ai lati e misura la prima distanza a terra a cui entra nell'immagine. Registra altezza, orientamento, inclinazione e aree occultate. Controlla immagine ed esposizione nelle condizioni di luce previste.
3. Per usi geometrici, acquisisci immagini di una scacchiera con passo noto in pose diverse, mantenendo la risoluzione operativa. Stima intrinseci e distorsione e valida la riproiezione su immagini tenute da parte. Ripeti la verifica dopo spostamento del supporto o cambio di risoluzione. [Piano di calibrazione e fusione](../gap-visione-lidar-fusione.md)

## LiDAR COIN-D6

Il test separato è in `tests/test_lidar.py`. Verifica il modello e il montaggio effettivi. L'altezza di circa **74 cm** è riferita e va rimisurata.

1. Misura da terra la quota del piano di scansione e la posa rispetto al telaio. Con il test 2D del progetto, confronta distanze riportate con bersagli misurati a più distanze e angoli, incluso il centro davanti al muso. [Prova LiDAR](../../README_boyz-terminator-main.md#mappa-2d-del-lidar)
2. Registra l'errore angolare e di distanza, la ripetibilità e la zona minima leggibile. Verifica quali oggetti bassi restano sotto il piano di scansione. Conserva schermate e misure dei bersagli. Esegui le prove di visibilità con oggetti inanimati.
3. Per integrare LiDAR e camere, misura la posa relativa e verifica l'allineamento su bersagli comuni. Associa timestamp coerenti alle misure. La procedura di integrazione e validazione è un lavoro futuro. [Analisi dei gap](../gap-visione-lidar-fusione.md)

| Dispositivo | Posa e altezza m | Riferimento usato | Misura o scarto | Zona cieca osservata | Evidenza |
| --- | --- | --- | --- | --- | --- |
| EMEET anteriore |  |  |  |  |  |
| EMEET posteriore |  |  |  |  |  |
| CSI |  |  |  |  |  |
| COIN-D6 |  |  |  |  |  |
