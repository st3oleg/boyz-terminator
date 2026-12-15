"""Bound the size of test video snapshots before sending them over the network."""

from io import BytesIO


COMPACT_MAX_BYTES = 25_000


def compact_jpeg(payload):
    """Keep a small JPEG as-is, otherwise find the best quality within the budget."""
    from PIL import Image

    if len(payload) <= COMPACT_MAX_BYTES:
        return payload, None

    try:
        with Image.open(BytesIO(payload), formats=("JPEG",)) as source:
            if source.size != (640, 480):
                raise ValueError("La compressione JPEG richiede 640 × 480.")
            image = source.convert("RGB")
    except OSError as exc:
        raise ValueError("JPEG USB 1 non decodificabile.") from exc

    best = None
    low, high = 15, 85
    while low <= high:
        quality = (low + high) // 2
        output = BytesIO()
        image.save(output, "JPEG", quality=quality, optimize=True, subsampling=2)
        size = output.tell()
        if size <= COMPACT_MAX_BYTES:
            best = (output.getvalue(), quality)
            low = quality + 1
        else:
            high = quality - 1

    if best is None:
        raise ValueError("JPEG troppo dettagliato per il limite di 25 KB.")
    return best
