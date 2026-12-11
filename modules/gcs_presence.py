"""Presence timing for Autopilota served directly by the Rover."""

from uuid import uuid4


GCS_PROTOCOL = "terminator-gcs-v1"
GCS_PRESENCE_PERIOD_S = 0.2
GCS_REPLY_TIMEOUT_S = 1.5
GCS_PRESENCE_TIMEOUT_S = 4.0
GCS_SEND_TIMEOUT_S = 0.25


class GcsPresence:
    def __init__(self):
        self.pending = None
        self.last_valid_at = None

    def issue(self, now):
        if self.pending is not None and now - self.pending[1] <= GCS_REPLY_TIMEOUT_S:
            return None
        challenge = uuid4().hex
        self.pending = (challenge, now)
        return challenge

    def accept(self, challenge, now):
        if self.pending is None:
            return
        expected, sent_at = self.pending
        if challenge == expected and 0 <= now - sent_at <= GCS_REPLY_TIMEOUT_S:
            self.last_valid_at = sent_at
            self.pending = None

    def is_fresh(self, now):
        return self.last_valid_at is not None and now - self.last_valid_at <= GCS_PRESENCE_TIMEOUT_S
