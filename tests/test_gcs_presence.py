import unittest

from modules.gcs_presence import GcsPresence


class GcsPresenceTest(unittest.TestCase):
    def test_only_current_challenge_can_grant_presence_within_one_and_a_half_seconds(self):
        presence = GcsPresence()
        first = presence.issue(10.0)
        self.assertIsNone(presence.issue(11.5))
        presence.accept("unmatched", 11.5)
        self.assertFalse(presence.is_fresh(11.5))
        presence.accept(first, 11.5)
        self.assertTrue(presence.is_fresh(11.5))

        second = presence.issue(11.6)
        presence.accept(second, 13.11)
        third = presence.issue(13.2)
        presence.accept(second, 13.3)
        self.assertEqual(presence.last_valid_at, 10.0)
        presence.accept(third, 13.4)
        self.assertEqual(presence.last_valid_at, 13.2)

    def test_four_second_watchdog_uses_send_time_and_rejects_replayed_response(self):
        presence = GcsPresence()
        challenge = presence.issue(10.0)
        presence.accept(challenge, 11.3)
        presence.accept(challenge, 13.9)
        self.assertTrue(presence.is_fresh(14.0))
        self.assertFalse(presence.is_fresh(14.01))
