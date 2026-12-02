"""Time-based interpolation for manual motor commands."""


class MotorRamp:
    def __init__(self, duration_s=1.0, delay_s=0.0):
        self.duration_s = duration_s
        self.delay_s = delay_s
        self.target = None

    def retarget(self, current, target, now):
        if target == self.target:
            return
        self.target = None if current == target else target
        self.origin = current
        self.started_at = now + self.delay_s

    def cancel(self):
        self.target = None

    def output(self, now):
        if self.target is None or now < self.started_at:
            return None
        fraction = min(1.0, max(0.0, (now - self.started_at) / self.duration_s))
        outputs = tuple(round(start + (end - start) * fraction)
                        for start, end in zip(self.origin, self.target))
        if fraction == 1.0:
            self.cancel()
        return outputs
