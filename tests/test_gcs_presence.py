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

    def test_diagnostics_record_late_and_unanswered_requests_without_challenges(self):
        presence = GcsPresence()
        first = presence.issue(10.0)
        presence.accept(first, 10.1)
        second = presence.issue(10.2)
        third = presence.issue(11.9)
        presence.accept(second, 12.0)
        presence.accept(third, 13.5)
        presence.issue(13.6)

        report = presence.diagnostics(14.2)
        self.assertEqual(report["last_valid_age_ms"], 4200)
        self.assertFalse(presence.is_fresh(14.2))
        self.assertEqual(report["recent_requests"], [
            {"outcome": "accepted", "rtt_ms": 100, "sent_age_ms": 4200},
            {"outcome": "reply_after_retry", "rtt_ms": 1800, "sent_age_ms": 4000},
            {"outcome": "late", "rtt_ms": 1600, "sent_age_ms": 2300},
            {"outcome": "pending", "sent_age_ms": 600},
        ])

    def test_diagnostics_keep_only_the_most_recent_twelve_requests(self):
        presence = GcsPresence()
        for now in range(0, 40, 2):
            presence.issue(now)

        requests = presence.diagnostics(40)["recent_requests"]
        self.assertEqual(len(requests), 12)
        self.assertEqual(requests[0], {"outcome": "no_reply_before_retry", "sent_age_ms": 24000})
        self.assertEqual(requests[-1], {"outcome": "pending", "sent_age_ms": 2000})
