import unittest

from modules.motor_ramp import MotorRamp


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
