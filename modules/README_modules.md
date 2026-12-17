# modules

## Navigazione per l’IA

Per GNSS/RTCM parti da [gps.py](gps.py) e [rtcm_client.py](rtcm_client.py). Per riproduzione dal browser segui [web_replay.py](web_replay.py), [route_replay.py](route_replay.py) e [pure_pursuit.py](pure_pursuit.py). Per il controllore da terminale parti da [follow_route.py](follow_route.py). Per eventi HP segui [hub_reporter.py](hub_reporter.py) e [hub_outbox.py](hub_outbox.py). Per trazione leggi [motor.py](motor.py) e [motor_ramp.py](motor_ramp.py) con le regole di [AGENTS.md](../AGENTS.md).

[Indice della cartella superiore](../README_boyz-terminator-main.md).

## Registrazione supervisionata

[web_replay.py](web_replay.py) avvia [replay_offsets.py](replay_offsets.py) e [replay_sensors.py](replay_sensors.py) per ogni segmento. Il primo associa gli scarti, il secondo salva il registro grezzo. [replay_recorder.py](replay_recorder.py) coordina gli allegati facoltativi e usa [replay_log.py](replay_log.py) per il registro guida completo. Vedi [formati e limiti](../docs/telemetro-lidar.md).

## Inventario della cartella

### File

- [camera_presets.py](camera_presets.py)
- [csi_camera.py](csi_camera.py)
- [filare_recording.py](filare_recording.py)
- [follow_route.py](follow_route.py)
- [geofence_store.py](geofence_store.py)
- [gps.py](gps.py)
- [hub_outbox.py](hub_outbox.py)
- [hub_reporter.py](hub_reporter.py)
- [imu.py](imu.py)
- [lane_memory.py](lane_memory.py)
- [lidar_coin_d6.py](lidar_coin_d6.py)
- [lidar_lane.py](lidar_lane.py)
- [lidar_live.py](lidar_live.py)
- [mission_archive.py](mission_archive.py)
- [motor.py](motor.py)
- [motor_ramp.py](motor_ramp.py)
- [pure_pursuit.py](pure_pursuit.py)
- [replay_log.py](replay_log.py)
- [replay_offsets.py](replay_offsets.py)
- [replay_recorder.py](replay_recorder.py)
- [replay_sensors.py](replay_sensors.py)
- [route_replay.py](route_replay.py)
- [rtcm_client.py](rtcm_client.py)
- [web_replay.py](web_replay.py)
- [witmotion.py](witmotion.py)
- [witmotion_collector.py](witmotion_collector.py)

### Cartelle di servizio

- [__pycache__/](__pycache__/) contiene metadati o file generati localmente.
