"""Presence timing for Autopilota served directly by the Rover."""

from collections import deque
from uuid import uuid4


GCS_PROTOCOL = "terminator-gcs-v1"
GCS_PRESENCE_PERIOD_S = 0.2
GCS_REPLY_TIMEOUT_S = 1.5
GCS_PRESENCE_TIMEOUT_S = 4.0
GCS_SEND_TIMEOUT_S = 0.25
GCS_PRESENCE_HISTORY_SIZE = 12


class GcsPresence:
    def __init__(self):
        self.pending = None
        self.last_valid_at = None
        self._recent = deque(maxlen=GCS_PRESENCE_HISTORY_SIZE)

    def issue(self, now):
        if self.pending is not None:
            if now - self.pending[1] <= GCS_REPLY_TIMEOUT_S:
                return None
            if self._recent[-1]["outcome"] == "pending":
                self._recent[-1]["outcome"] = "no_reply_before_retry"
        challenge = uuid4().hex
        self.pending = (challenge, now)
        self._recent.append({"challenge": challenge, "sent_at": now, "outcome": "pending"})
        return challenge

    def accept(self, challenge, now):
        if self.pending is not None and challenge == self.pending[0]:
            sent_at = self.pending[1]
            accepted = 0 <= now - sent_at <= GCS_REPLY_TIMEOUT_S
            if accepted:
                self.last_valid_at = sent_at
                self.pending = None
            self._recent[-1].update(
                outcome="accepted" if accepted else "late",
                rtt_ms=round((now - sent_at) * 1000),
            )
        else:
            for attempt in reversed(self._recent):
                if attempt["outcome"] == "no_reply_before_retry" and attempt["challenge"] == challenge:
                    attempt.update(outcome="reply_after_retry", rtt_ms=round((now - attempt["sent_at"]) * 1000))
                    break

    def is_fresh(self, now):
        return self.last_valid_at is not None and now - self.last_valid_at <= GCS_PRESENCE_TIMEOUT_S

    def diagnostics(self, now):
        return {
            "last_valid_age_ms": None if self.last_valid_at is None else round((now - self.last_valid_at) * 1000),
            "reply_timeout_ms": round(GCS_REPLY_TIMEOUT_S * 1000),
            "presence_timeout_ms": round(GCS_PRESENCE_TIMEOUT_S * 1000),
            "recent_requests": [
                {**{key: value for key, value in attempt.items() if key not in ("challenge", "sent_at")},
                 "sent_age_ms": round((now - attempt["sent_at"]) * 1000)}
                for attempt in self._recent
            ],
        }
