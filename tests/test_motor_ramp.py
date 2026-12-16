import unittest

from modules.motor_ramp import MotorRamp, TeleopMotorRamp


class MotorRampTest(unittest.TestCase):
    def test_waits_until_latest_target_is_stable(self):
        ramp = MotorRamp(delay_s=0.3)
        ramp.retarget((0, 0), (20, 20), 0.0)
        self.assertIsNone(ramp.output(0.1))
        ramp.retarget((0, 0), (30, 30), 0.1)
        self.assertIsNone(ramp.output(0.39))
        self.assertEqual(ramp.output(0.9), (15, 15))

    def test_stop_cancels_pending_target_before_it_moves(self):
        ramp = MotorRamp(delay_s=0.3)
        ramp.retarget((0, 0), (20, 20), 0.0)
        ramp.cancel()
        self.assertIsNone(ramp.output(1.0))

    def test_increase_and_decrease_take_one_second(self):
        ramp = MotorRamp()
        ramp.retarget((0, 20), (50, -20), 10.0)
        self.assertEqual(ramp.output(10.0), (0, 20))
        self.assertEqual(ramp.output(10.5), (25, 0))
        self.assertEqual(ramp.output(11.0), (50, -20))
        self.assertIsNone(ramp.output(12.0))

    def test_retarget_uses_current_output_and_cancel_discards_the_target(self):
        ramp = MotorRamp()
        ramp.retarget((0, 0), (50, 50), 10.0)
        ramp.retarget(ramp.output(10.4), (30, 40), 10.4)
        self.assertEqual(ramp.output(10.4), (20, 20))
        self.assertEqual(ramp.output(10.9), (25, 30))
        ramp.cancel()
        self.assertIsNone(ramp.output(12.0))

    def test_duplicate_target_does_not_restart_the_ramp(self):
        ramp = MotorRamp()
        ramp.retarget((0, 0), (50, 50), 10.0)
        ramp.retarget(ramp.output(10.5), (50, 50), 10.5)
        self.assertEqual(ramp.output(11.0), (50, 50))


class TeleopMotorRampTest(unittest.TestCase):
    def setUp(self):
        self.ramp = TeleopMotorRamp()
        self.ramp.retarget((40, 40), 0.0)

    def test_base_waits_150_ms_then_ramps_for_500_ms(self):
        self.assertEqual(self.ramp.output(0.149), (0, 0))
        self.assertEqual(self.ramp.output(0.40), (20, 20))
        self.assertEqual(self.ramp.output(0.65), (40, 40))

    def test_trial_restarts_the_wait_then_ramps_in_100_ms(self):
        self.assertEqual(self.ramp.output(1.0), (40, 40))
        self.ramp.retarget((30, 30), 1.0, trial=True)
        self.ramp.retarget((20, 20), 1.05, trial=True)
        self.assertEqual(self.ramp.output(1.149), (40, 40))
        self.assertEqual(self.ramp.output(1.20), (30, 30))
        self.assertEqual(self.ramp.output(1.26), (20, 20))

    def test_standard_command_resets_trial_timing_even_with_same_target(self):
        self.ramp.output(1.0)
        self.ramp.retarget((20, 20), 1.0, trial=True)
        self.ramp.retarget((20, 20), 1.05, trial=False)
        self.assertEqual(self.ramp.output(1.20), (40, 40))
        self.assertEqual(self.ramp.output(1.45), (30, 30))
        self.assertEqual(self.ramp.output(1.71), (20, 20))

    def test_right_turn_builds_over_500_ms_and_releases_in_100_ms(self):
        self.ramp.output(1.0)
        self.ramp.set_turn(1, 1.0)
        for step in range(1, 6):
            now = 1.0 + step / 10
            self.ramp.refresh_turn(1, now)
            self.assertEqual(self.ramp.output(now), (40 + step, 40 - step))
        self.ramp.set_turn(0, 1.5)
        self.assertEqual(self.ramp.output(1.54), (43, 37))
        self.assertEqual(self.ramp.output(1.6), (40, 40))

    def test_steering_returns_to_new_gradino_changed_while_holding(self):
        self.ramp.output(1.0)
        self.ramp.set_turn(-1, 1.0)
        self.ramp.refresh_turn(-1, 1.25)
        self.assertEqual(self.ramp.output(1.5), (35, 45))
        self.ramp.refresh_turn(-1, 1.5)
        self.ramp.retarget((50, 30), 1.5)
        self.ramp.set_turn(0, 1.5)
        self.assertEqual(self.ramp.output(1.60), (40, 40))
        self.assertEqual(self.ramp.output(2.15), (50, 30))

    def test_lost_hold_expires_and_late_keepalive_cannot_restore_it(self):
        self.ramp.output(1.0)
        self.ramp.set_turn(1, 1.0)
        self.assertEqual(self.ramp.output(1.3), (43, 37))
        self.ramp.refresh_turn(1, 1.36)
        self.ramp.output(1.36)
        self.ramp.refresh_turn(1, 1.40)
        self.assertEqual(self.ramp.output(1.46), (40, 40))

    def test_steering_leaves_a_stationary_side_stopped_and_cancel_clears_all(self):
        self.ramp.cancel()
        self.ramp.retarget((0, 100), 0.0)
        self.ramp.output(1.0)
        self.ramp.set_turn(1, 1.0)
        self.ramp.refresh_turn(1, 1.25)
        self.assertEqual(self.ramp.output(1.5), (0, 95))
        self.ramp.cancel()
        self.ramp.refresh_turn(1, 1.55)
        self.assertEqual(self.ramp.output(2.0), (0, 0))
