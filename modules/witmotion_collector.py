"""Publish live angles from the GitHub WitMotion client for Rover telemetry."""

import asyncio
import json
import logging
import os
import signal
import time

from modules.witmotion import ADDRESS, MAX_AGE_S, SAMPLE_PATH, SOURCE


def publish_sample(path, sample):
    age = time.time() - sample.t
    if not 0 <= age <= MAX_AGE_S:
        return
    temporary = path.with_suffix(".tmp")
    data = {
        "source": SOURCE, "roll": sample.roll, "pitch": sample.pitch, "yaw": sample.yaw,
        "last_update": sample.t, "received_monotonic": time.monotonic() - age,
    }
    temporary.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")
    temporary.replace(path)


async def collect(client_type, address, path):
    def clear_sample(*_):
        path.unlink(missing_ok=True)

    clear_sample()
    while True:
        client = client_type(on_status=logging.info, on_disconnect=clear_sample)
        try:
            logging.info("Ricerca WT9011DCL %s con il client GitHub", address)
            candidates = await client.scan(timeout=10)
            device = next((device for device, _, _ in candidates if device.address.upper() == address), None)
            if device is None:
                raise TimeoutError("Sensore configurato non rilevato")
            logging.info("WT9011DCL rilevato, connessione in corso")
            await asyncio.wait_for(client.connect_device(device), timeout=30)
            logging.info("WT9011DCL connesso, in attesa dei campioni")
            samples = client.stream()
            while client.is_connected:
                sample = await asyncio.wait_for(anext(samples), timeout=3)
                if client.is_connected:
                    publish_sample(path, sample)
        except Exception as exc:
            logging.warning("Raccolta WT9011DCL interrotta: %r", exc)
        finally:
            clear_sample()
            try:
                await asyncio.wait_for(client.disconnect(), timeout=5)
            except Exception as exc:
                logging.warning("Chiusura della connessione WT9011DCL: %r", exc)
        await asyncio.sleep(2)


async def run():
    from wt9011.client import WitClient

    # systemd invia SIGTERM, mentre il test in primo piano usa Ctrl+C.
    task = asyncio.current_task()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, task.cancel)
    address = os.environ.get("WITMOTION_BLE_ADDRESS", ADDRESS).upper()
    await collect(WitClient, address, SAMPLE_PATH)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        asyncio.run(run())
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
