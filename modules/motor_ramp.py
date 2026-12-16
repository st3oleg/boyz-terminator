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


class TeleopMotorRamp:
    """Keep the persistent motor command and the held steering correction independent."""

    def __init__(self):
        self.base = MotorRamp(duration_s=0.5, delay_s=0.15)
        self.turn_ramp = MotorRamp()
        self.cancel()

    @property
    def pending(self):
        return self.base.target is not None

    def retarget(self, target, now, *, trial=None):
        if trial is not None:
            delay, duration = (0.1, 0.1) if trial else (0.15, 0.5)
            if (self.base.delay_s, self.base.duration_s) != (delay, duration):
                self.base.cancel()
                self.base.delay_s = delay
                self.base.duration_s = duration
        self.base.retarget(self.base_output, target, now)

    def set_turn(self, direction, now):
        if direction != self.turn:
            self.turn_ramp.duration_s = 0.5 if direction else 0.1
            self.turn_ramp.retarget((self.turn_output,), (5 * direction,), now)
            self.turn = direction
        self.turn_expires = now + 0.35 if direction else 0

    def refresh_turn(self, direction, now):
        if direction and direction == self.turn and now < self.turn_expires:
            self.turn_expires = now + 0.35

    def cancel(self):
        self.base.cancel()
        self.turn_ramp.cancel()
        self.base_output = (0, 0)
        self.turn_output = 0
        self.turn = 0
        self.turn_expires = 0

    def output(self, now):
        if self.turn and now >= self.turn_expires:
            self.set_turn(0, now)
        self.base_output = self.base.output(now) or self.base_output
        (self.turn_output,) = self.turn_ramp.output(now) or (self.turn_output,)
        left, right = self.base_output
        return (self._apply_turn(left, self.turn_output),
                self._apply_turn(right, -self.turn_output))

    @staticmethod
    def _apply_turn(base, correction):
        # A steering correction may slow a side to zero, but never start or reverse it.
        if base > 0:
            return max(0, min(100, base + correction))
        if base < 0:
            return min(0, max(-100, base + correction))
        return 0
