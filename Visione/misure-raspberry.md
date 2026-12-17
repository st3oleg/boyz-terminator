# Prove offline sul Raspberry Pi 4, 16 dicembre 2026

## Raspberry Pi 4 · Confronto delle risoluzioni

YOLO11n a ogni immagine. YOLO11n Pose parte solo se la confidenza di almeno una persona raggiunge il 50%. La prova usa i primi fotogrammi indicati nella colonna Pose per ciascun MKV. Le riprese sono le stesse sul PC e sul Rover, verificate con SHA-256.

| Ingresso | Thread | Video | FPS | Pose / frame | P95 ms | CPU media / totale | CPU processo / core | RAM sistema / totale MiB | RAM processo / totale MiB | °C max |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 640×480 | 2 | Persona | 0,973 | 120 / 120 | 1056,4 | 54,8% / 100% | 1,84 / 4 | 1903 / 3790 | 215,3 / 3790 | 52,1 |
| 640×480 | 2 | Filare 1 | 1,983 | 0 / 120 | 517,2 | 53,6% / 100% | 1,80 / 4 | 1900 / 3790 | 215,3 / 3790 | 51,6 |
| 640×480 | 3 | Persona | 1,124 | 120 / 120 | 910,1 | 71,5% / 100% | 2,48 / 4 | 1906 / 3790 | 215,6 / 3790 | 52,6 |
| 640×480 | 3 | Filare 1 | 2,297 | 0 / 120 | 457,3 | 71,3% / 100% | 2,45 / 4 | 1902 / 3790 | 215,6 / 3790 | 52,6 |
| 416×320 | 2 | Persona | 2,010 | 120 / 120 | 517,9 | 52,4% / 100% | 1,76 / 4 | 1850 / 3790 | 161,2 / 3790 | 51,6 |
| 416×320 | 2 | Filare 1 | 3,882 | 0 / 120 | 270,9 | 51,0% / 100% | 1,71 / 4 | 1846 / 3790 | 161,3 / 3790 | 50,6 |
| 416×320 | 3 | Persona | 2,304 | 120 / 120 | 455,4 | 71,5% / 100% | 2,46 / 4 | 1843 / 3790 | 161,6 / 3790 | 54,5 |
| 416×320 | 3 | Filare 1 | 4,873 | 0 / 120 | 221,9 | 70,2% / 100% | 2,43 / 4 | 1844 / 3790 | 161,6 / 3790 | 54,0 |
| 320×256 | 2 | Persona | 3,372 | 120 / 120 | 312,7 | 53,4% / 100% | 1,78 / 4 | 1835 / 3790 | 143,1 / 3790 | 52,1 |
| 320×256 | 2 | Filare 1 | 6,997 | 0 / 120 | 151,5 | 52,0% / 100% | 1,75 / 4 | 1828 / 3790 | 143,1 / 3790 | 51,6 |

La CPU del processo è espressa in core equivalenti medi. I thread non riservano core esclusivi. La RAM di sistema è il totale meno la memoria disponibile minima. Include il processo. La RAM del processo è il massimo RSS campionato. I picchi non sono necessariamente simultanei.

P95 indica il tempo per fotogramma al 95° percentile. Le misure includono lettura, adattamento senza distorsione, inferenza e selezione dei riquadri. Non includono il browser, la classificazione geometrica della postura, il tracking o la rete. Le temperature iniziali cambiano tra le prove e i modelli restano caricati anche quando Pose non viene eseguito.

## Raspberry Pi 4 - Fase 7.2, frequenza di Pose

Primi fotogrammi di ciascun MKV verificato con SHA-256. Rilevamento sempre attivo. Pose parte sul primo frame con una persona al 50% o oltre, poi ogni N frame con presenza continua. La colonna oltre 200 ms conta le elaborazioni che superano il tempo disponibile a 5 FPS. La prova misura la velocità massima offline, senza attese tra fotogrammi.

| Ingresso | Thread | Video | FPS | Pose / frame | P95 ms | CPU media / totale | CPU processo / core | RAM sistema / totale MiB | RAM processo / totale MiB | °C max | Pose ogni N | Oltre 200 ms | Max ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 320×256 | 3 | Persona | 4,156 | 120 / 120 | 270,0 | 69,7% / 100% | 2,39 / 4 | 1839 / 3790 | 143,3 / 3790 | 46,7 | 1 | 120 / 120 | 282,6 |
| 320×256 | 3 | Persona | 5,471 | 60 / 120 | 257,4 | 68,6% / 100% | 2,34 / 4 | 1839 / 3790 | 144,4 / 3790 | 49,7 | 2 | 60 / 120 | 279,6 |
| 320×256 | 3 | Persona | 6,077 | 40 / 120 | 268,0 | 68,2% / 100% | 2,33 / 4 | 1829 / 3790 | 142,6 / 3790 | 49,7 | 3 | 40 / 120 | 355,1 |
| 320×256 | 3 | Persona | 8,640 | 0 / 120 | 124,1 | 68,6% / 100% | 2,37 / 4 | 1807 / 3790 | 119,5 / 3790 | 51,6 | off | 0 / 120 | 138,8 |
| 320×256 | 3 | Filare 1 | 8,313 | 0 / 120 | 134,8 | 68,9% / 100% | 2,34 / 4 | 1834 / 3790 | 143,3 / 3790 | 47,2 | 1 | 0 / 120 | 180,5 |
| 320×256 | 3 | Filare 1 | 8,361 | 0 / 120 | 133,4 | 67,2% / 100% | 2,31 / 4 | 1835 / 3790 | 144,5 / 3790 | 51,1 | 2 | 0 / 120 | 154,2 |
| 320×256 | 3 | Filare 1 | 8,280 | 0 / 120 | 138,4 | 68,4% / 100% | 2,32 / 4 | 1829 / 3790 | 142,7 / 3790 | 50,6 | 3 | 0 / 120 | 147,1 |
| 320×256 | 3 | Filare 1 | 8,534 | 0 / 120 | 130,0 | 68,7% / 100% | 2,33 / 4 | 1807 / 3790 | 119,5 / 3790 | 51,6 | off | 0 / 120 | 136,3 |

La CPU del processo è espressa in core equivalenti medi. I thread non riservano core esclusivi. La RAM di sistema è il totale meno la memoria disponibile minima. Include il processo. La RAM del processo è il massimo RSS campionato. I picchi non sono necessariamente simultanei.

P95 indica il tempo per fotogramma al 95° percentile. Le misure includono lettura, adattamento senza distorsione, inferenza e selezione dei riquadri. Non includono il browser, la classificazione geometrica della postura, il tracking o la rete. Le temperature iniziali cambiano tra le prove e i modelli restano caricati anche quando Pose non viene eseguito.

## Confronto delle risoluzioni sul PC

| Formato | Rilevati / 776 | Confermati / 776 | Falsi positivi / 3.127 | Falsi confermati / 3.127 |
|---|---:|---:|---:|---:|
| 640×480 | 776 | 774 | 4 | 0 |
| 416×320 | 768 | 765 | 0 | 0 |
| 320×256 | 765 | 762 | 0 | 0 |

I conteggi usano intervalli di riferimento dei due filmati. Le transizioni incerte sono escluse. [Metodo e limiti](README_Visione.md).
