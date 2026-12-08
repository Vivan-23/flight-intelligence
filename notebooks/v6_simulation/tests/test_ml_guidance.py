"""Regression tests for the V5 notebook's guidance and GRU-window functions.

The pure functions are extracted from the notebook (no models or data loaded).
"""
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
import audit_ml_architecture as audit  # noqa: E402


class TestLearnedControlGuidance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        notebook = json.loads(audit.NOTEBOOK.read_text(encoding="utf-8"))
        cls.ns = audit.load_guidance_namespace(notebook)

    def step(self, previous, prediction):
        return audit.next_state(self.ns, previous, prediction)

    def test_learned_controls_change_enroute_motion(self):
        # Aligned with the destination so the turn residual is fully active.
        course = np.radians(self.ns["bearing_to_destination"](28.0, 77.0, 19.0896, 72.8656))
        previous = np.array([28.0, 77.0, 30000.0, 400.0, 0, 0, 0, np.sin(course), np.cos(course)])
        nominal = previous.copy()
        learned = previous.copy()
        learned[4:7] = [800.0, 0.03, 0.4]
        a, phase = self.step(previous, nominal)
        b, _ = self.step(previous, learned)
        self.assertEqual(phase, "enroute")
        self.assertGreater(abs(b[2] - a[2]), 1.0)   # altitude
        self.assertGreater(abs(b[6] - a[6]), 0.01)  # turn rate

    def test_residual_is_bounded(self):
        previous = np.array([28.0, 77.0, 30000.0, 400.0, 0, 0, 0, 0, 1.0])
        low, _ = self.step(previous, np.full(9, -1e6))
        high, _ = self.step(previous, np.full(9, 1e6))
        gain_limit = 2 * self.ns["MAX_VRATE_RESIDUAL_FPM"]
        self.assertLessEqual(abs(high[4] - low[4]), gain_limit + 1e-6)
        self.assertLessEqual(abs(high[6] - low[6]), 2 * self.ns["MAX_TURN_RESIDUAL_DEG_S"] + 1e-9)

    def test_arrival_phase_ignores_learned_controls(self):
        previous = np.array([19.1, 72.9, 2000.0, 150.0, 0, 0, 0, 0, 1.0])
        a, phase = self.step(previous, np.zeros(9))
        b, _ = self.step(previous, np.full(9, 9999.0))
        self.assertEqual(phase, "arrival")
        np.testing.assert_allclose(a, b)

    def test_non_finite_predictions_fall_back_to_nominal(self):
        previous = np.array([28.0, 77.0, 30000.0, 400.0, 0, 0, 0, 0, 1.0])
        a, _ = self.step(previous, previous.copy())
        bad = previous.copy()
        bad[4:7] = np.nan
        b, _ = self.step(previous, bad)
        nominal = self.ns["blend_learned_control"]
        self.assertEqual(nominal(5.0, float("nan"), 1.0, 1.0), 5.0)
        self.assertTrue(np.all(np.isfinite(b)))


    def test_adversarial_learned_controls_cannot_prevent_arrival(self):
        """Even a model that always predicts extreme controls must not stop capture."""
        dest = (19.0896, 72.8656)
        for bias in ([1500, 0.08, 3], [-3500, -0.12, -3], [0, 0, -3]):
            s = np.array([28.56, 77.10, 3000., 250., 0, 0, 0,
                          np.sin(np.radians(30)), np.cos(np.radians(30))])
            reached = False
            for _ in range(5000):
                d = self.ns["distance_to_destination"](s[0], s[1], *dest)
                if d <= 2 and s[2] <= 1500 and 120 <= s[3] <= 180 and abs(s[4]) <= 500:
                    reached = True
                    break
                p = s.copy()
                p[4:7] = bias
                guided, _ = self.ns["apply_phase_guidance"](s, p, *dest, 10.0)
                s = self.ns["advance_position"](s, self.ns["constrain_state"](s, guided, 10.0), 10.0)
            self.assertTrue(reached, bias)


class TestTrajectorySmoothness(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import guidance_smoothness_sim as sim
        cls.sim = sim
        notebook = json.loads(audit.NOTEBOOK.read_text(encoding="utf-8"))
        cls.ns = audit.load_guidance_namespace(notebook)

    def test_noisy_model_flight_is_smooth_and_arrives_at_approach_speed(self):
        rows, reached = self.sim.fly(self.ns, "VIDP", "VABB", "noisy", np.random.default_rng(1))
        self.assertTrue(reached)
        s = self.sim.summary(rows)
        self.assertLessEqual(s["max_dvrate"], 300.0 + 1e-6)   # fpm per 10 s step
        self.assertLessEqual(s["max_dturn"], 1.5 + 1e-6)      # deg/s per 10 s step
        self.assertLessEqual(s["max_daccel"], 0.02 + 1e-6)    # kt/s per 10 s step
        self.assertLessEqual(s["arrive_kt"], 145.0)          # slowed before capture
        # No orbiting: once within 5 km the aircraft lands within ~2 minutes.
        from v6_simulation.config import AIRPORTS
        self.assertLessEqual(self.sim.orbit_steps(self.ns, rows, AIRPORTS["VABB"]), 12)


class TestGruInputWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        notebook = json.loads(audit.NOTEBOOK.read_text(encoding="utf-8"))
        cls.ns = audit.load_guidance_namespace(notebook)

    def test_ten_second_history_is_resampled_to_twenty_seconds(self):
        history = np.arange(60, dtype=np.float32)[:, None].repeat(9, axis=1)
        window = self.ns["gru_input_window"](history, 10.0)
        self.assertEqual(window.shape, (30, 9))
        self.assertEqual(window[-1, 0], 59)
        np.testing.assert_array_equal(np.diff(window[:, 0]), 2)

    def test_short_history_is_front_padded(self):
        history = np.arange(30, dtype=np.float32)[:, None].repeat(9, axis=1)
        window = self.ns["gru_input_window"](history, 10.0)
        self.assertEqual(window.shape, (30, 9))
        self.assertEqual(window[-1, 0], 29)
        self.assertTrue(np.all(window[:15, 0] == window[15, 0]))

    def test_required_history(self):
        self.assertEqual(self.ns["gru_history_rows"](10.0), 60)
        self.assertEqual(self.ns["gru_history_rows"](20.0), 30)
        self.assertEqual(self.ns["gru_history_rows"](60.0), 30)


if __name__ == "__main__":
    unittest.main()
