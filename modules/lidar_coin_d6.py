import struct


BAUD_RATE = 230400
DEFAULT_PORT = "/dev/ttyUSB0"


class CoinD6Decoder:
    """Decode COIN-D6 packets into (angle in rover degrees, distance in mm, confidence)."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, chunk):
        self.buffer.extend(chunk)
        while len(self.buffer) >= 10:
            start = self.buffer.find(b"\xaa\x55")
            if start == -1:
                self.buffer[:] = b"\xaa" if self.buffer.endswith(b"\xaa") else b""
                break
            del self.buffer[:start]
            if len(self.buffer) < 10:
                break

            count = self.buffer[3]
            if not count:
                del self.buffer[:2]
                continue
            end = 10 + count * 3
            if len(self.buffer) < end:
                break
            packet = self.buffer[:end]
            del self.buffer[:end]
            first, last = struct.unpack_from("<HH", packet, 4)
            angle = (first >> 1) / 64
            step = (((last >> 1) / 64 - angle) % 360) / (count - 1) if count > 1 else 0
            # The sensor faces backwards. Rotate angles into the rover frame.
            samples = [
                ((angle + step * index + 180) % 360, distance / 4, confidence)
                for index, (confidence, distance) in enumerate(struct.iter_unpack("<BH", packet[10:]))
            ]
            yield angle, samples
