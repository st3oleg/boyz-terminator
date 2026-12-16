# static

## Navigazione per l’IA

Per grafici e campioni parti da [scatter_analysis.html](scatter_analysis.html). Per la plancia apri [index.html](index.html). Per riproduzione e vigneto apri le coppie HTML/JS qui elencate e confrontale con le pagine dell’[Hub HP](../../HP-linux/hub/README_HP-linux-hub.md).

[Indice della cartella superiore](../README_boyz-terminator-main.md).

## Inventario della cartella

### File

- [autopilota.html](autopilota.html) contiene Automatico di recupero, servito dal Rover su `/automatico.html`. La rotta `/plancia.html` apre la Plancia sull’HP.
- [autopilota2.html](autopilota2.html) riprende la pagina Automatico con WebRTC. Si apre su `/autopilota2.html` dalla porta 8080 del Rover. Usa MediaMTX sulla porta HTTPS 8443, con profilo 30 FPS per la camera principale e 2 FPS per le secondarie. Il WebSocket `/ws/autopilota2` richiede GCS. I gradini di questa pagina usano 100 ms di attesa e 100 ms di rampa. STOP, Spazio e gli arresti per perdita del collegamento restano immediati.
- [autopilota2-video.js](autopilota2-video.js) apre le sessioni WHEP di Autopilota 2.
- [camera_view.html](camera_view.html)
- [impostazioni_widgets.html](impostazioni_widgets.html)
- [index.html](index.html)
- [riproduzione.html](riproduzione.html)
- [riproduzione.js](riproduzione.js)
- [runtime-config.js](runtime-config.js)
- [scatter_analysis.html](scatter_analysis.html)
- [vigneto.html](vigneto.html)
- [vineyard.js](vineyard.js)
