# Registrazioni del 17 dicembre 2026

I collegamenti alle cartelle e agli export funzionano sul PC con le registrazioni del 17 dicembre. Su GitHub è disponibile solo la documentazione.

**Prima prova da analizzare** · [16:45:12, PWM 60%](Anello_2026-12-17_16-45-12_PWM60/) · [Dati e criteri di verifica](../../docs/prove-anello-2026-12-17.md) · [Guida telemetro](../../docs/telemetro-lidar.md)

Il PC conserva 72 file del Raspberry con impronte SHA-256 distinte e sette export del browser. I conteggi per cartella includono i due export A, mentre i cinque export condivisi sono elencati in fondo. Le 14 cartelle del pomeriggio contengono segmenti di durata diversa. Per confrontare le prove conserva separati i dati grezzi, i confronti diretti e le stime interpolate.

Orari locali italiani (UTC+1). I nomi degli export del browser con suffisso Z usano UTC. Le registrazioni del mattino mantengono le cartelle originali. I quattro segmenti del giro sono in [17-12-26-totale](17-12-26-totale/).

## AnelloFilari1 del pomeriggio

Ogni cartella contiene i dati originali di un segmento. Il nome di video e LiDAR riprende la base del JSON della missione, come richiesto dal telemetro offline. Le sessioni condivise conservano gli export del browser interi.

| Inizio | File | Contenuto | Export condivisi |
|---|---:|---|---|
| [14:45:35](Anello_2026-12-17_14-45-35_Scostamenti/) | 1 | Solo CSV | — |
| [15:15:24](Anello_2026-12-17_15-15-24_Video_breve/) | 5 | Video di 2 s, sensori fino alle 15:25:37 | — |
| [15:27:01](Anello_2026-12-17_15-27-01_Sensori/) | 2 | Scostamenti e sensori | — |
| [15:36:48](Anello_2026-12-17_15-36-48_Sensori/) | 2 | Scostamenti e sensori | [Browser](Export_condivisi_2026-12-17/15-36-48_a_15-42-05/) |
| [15:37:22](Anello_2026-12-17_15-37-22_Sensori/) | 2 | Scostamenti e sensori | [Browser](Export_condivisi_2026-12-17/15-36-48_a_15-42-05/) |
| [15:38:02](Anello_2026-12-17_15-38-02_Sensori/) | 2 | Scostamenti e sensori | [Browser](Export_condivisi_2026-12-17/15-36-48_a_15-42-05/) |
| [15:42:22](Anello_2026-12-17_15-42-22_Sensori/) | 2 | Scostamenti e sensori | — |
| [15:42:49](Anello_2026-12-17_15-42-49_Sensori/) | 2 | Scostamenti e sensori | — |
| [16:01:39](Anello_2026-12-17_16-01-39_PWM40/) | 4 | PWM 40%, include i due export A | [Browser](Export_condivisi_2026-12-17/16-01-39_e_16-04-53/) |
| [16:04:53](Anello_2026-12-17_16-04-53_PWM58/) | 2 | PWM 58% | [Browser](Export_condivisi_2026-12-17/16-01-39_e_16-04-53/) |
| [16:41:09](Anello_2026-12-17_16-41-09_PWM40/) | 6 | PWM 40%, video dalle 16:41:11 | [Browser](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/) |
| [16:41:35](Anello_2026-12-17_16-41-35_PWM40/) | 6 | PWM 40%, video | [Browser](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/) |
| [16:45:12](Anello_2026-12-17_16-45-12_PWM60/) | 6 | PWM 60%, video fino alle 16:55:15 | [Browser](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/) |
| [16:55:32](Anello_2026-12-17_16-55-32_PWM60/) | 2 | PWM 60%, solo sensori e scostamenti | [Browser](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/) |

## Come confrontare le prove

- Filare1.csv copre dalle 15:36:50 alle 15:41:42. Include solo parte del primo e del terzo segmento.
- A comprende 667 campioni. B ripete A e aggiunge 1.157 campioni al 58%. Per il totale usare B una sola volta.
- Il CSV guida da 4.059 righe comprende 46, 1.030, 2.940 e 43 campioni. Per la prova delle 16:45:12 selezionare il segmento 3.
- Il telemetro 16.45_corsia copre dalle 16:40:30 alle 16:58:37. La sua durata supera quella del video.

## Controlli per ogni cartella

1. Leggere gli orari iniziale e finale di ciascun flusso. Verificare che gli identificativi della missione, del video e dei sensori corrispondano.
2. Controllare i contatori di fotogrammi, campioni e perdite. Annotare i file assenti e le pause.
3. Per il confronto con la guida usare `campione_utc`. Distinguere le righe `OK` e `OK interpolato` e conteggiare anche quelle escluse.
4. Separare rettilinei e svolte. Annotare la stabilità delle linee e delle estremità al passaggio nella corsia successiva.

## File condivisi

- [Filare1.csv](Export_condivisi_2026-12-17/15-36-48_a_15-42-05/Filare1.csv)
- [B_Guida_AnelloFilari1_raccordi_pianificati_2026-12-17T15-01-39.020Z_PWMvariabile.csv](Export_condivisi_2026-12-17/16-01-39_e_16-04-53/B_Guida_AnelloFilari1_raccordi_pianificati_2026-12-17T15-01-39.020Z_PWMvariabile.csv)
- [B_percorso-AnelloFilari1_raccordi_pianificati-1797519699641.jsonl](Export_condivisi_2026-12-17/16-01-39_e_16-04-53/B_percorso-AnelloFilari1_raccordi_pianificati-1797519699641.jsonl)
- [16.45_corsia-2026-12-17T15-58-37.490Z.csv](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/16.45_corsia-2026-12-17T15-58-37.490Z.csv)
- [Guida_AnelloFilari1_raccordi_pianificati_2026-12-17T15-41-09.273Z_PWMvariabile.csv](Export_condivisi_2026-12-17/16-41-09_a_16-55-41/Guida_AnelloFilari1_raccordi_pianificati_2026-12-17T15-41-09.273Z_PWMvariabile.csv)
