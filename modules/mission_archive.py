import asyncio
import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import quote, urlencode, urlsplit, urlunsplit
from urllib.request import Request, build_opener

from modules.hub_reporter import NoRedirect


def mission_body(mission):
    if not isinstance(mission, dict) or not isinstance(mission.get("points"), list):
        raise ValueError("Missione non valida")
    return json.dumps(mission, allow_nan=False, sort_keys=True, separators=(",", ":")).encode()


def upload_mission(filename, content):
    endpoint = urlsplit(os.environ.get("ROVER_HUB_URL", ""))
    device = os.environ.get("ROVER_HUB_DEVICE_ID", "")
    token = os.environ.get("ROVER_HUB_TOKEN", "")
    if (
        endpoint.scheme != "https" or not endpoint.hostname or endpoint.username or endpoint.password
        or endpoint.path != "/api/v1/events" or endpoint.query or endpoint.fragment or not device or not token
    ):
        raise ValueError("Archivio HP non configurato")
    path = "/api/v1/recordings/" + quote(device, safe="") + "/mission"
    url = urlunsplit((endpoint.scheme, endpoint.netloc, path, urlencode({"filename": filename}), ""))
    request = Request(url, data=content, method="PUT", headers={
        "Authorization": "Bearer " + token, "Content-Type": "application/json"
    })
    with build_opener(NoRedirect()).open(request, timeout=14) as response:
        receipt = json.loads(response.read(4096))
    if receipt != {"status": "archived", "sha256": hashlib.sha256(content).hexdigest()}:
        raise ValueError("Ricevuta archivio HP non valida")


def save_local_mission(directory, filename, content):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / filename
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".mission-", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return str(destination)



async def persist_mission(directory, filename, content):
    try:
        await asyncio.wait_for(asyncio.to_thread(upload_mission, filename, content), timeout=15)
    except (OSError, ValueError, RecursionError):
        path = await asyncio.to_thread(save_local_mission, directory, filename, content)
        return "rover", path
    return "hp", filename
