"""Deterministic simulated histories. Run with unittest discovery."""
import importlib.util
import json
from pathlib import Path
import unittest

ENGINE = Path(__file__).parents[1] / "custom_components/tugs_equipment/engine.py"
spec = importlib.util.spec_from_file_location("equipment_engine", ENGINE)
engine = importlib.util.module_from_spec(spec)
spec.loader.exec_module(engine)


class EquipmentTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "driver": "power", "start": 10, "stop": 5, "days": 0,
            "correlate_floats": True,
            "cycles": 3, "settle": 10, "minimum_run": 35,
            "warning_percent": 20, "critical_percent": 50, "response": 20,
            "inputs": [
                {"entity": "level", "role": "level", "polarity": "off", "delay": 0,
                 "severity": "warning", "label": "Operating float"},
                {"entity": "high", "role": "high", "polarity": "on", "delay": 10,
                 "severity": "critical", "label": "High float"},
                {"entity": "leak", "role": "leak", "polarity": "on", "delay": 0,
                 "severity": "critical", "label": "Floor leak"},
                {"entity": "energy", "role": "energy"},
            ],
        }
        self.monitor = engine.Monitor(self.config)
        self.now = 0

    def tick(self, elapsed, power=0, **overrides):
        self.now += elapsed
        return self.monitor.tick(self.now, {
            "power": power, "level": "on", "high": "off", "leak": "off",
            "energy": 5, **overrides,
        })

    def cycle(self, power=100, spike=None, energy=0.01):
        self.tick(10)
        self.tick(10, power)
        self.tick(10, power)
        self.tick(10, spike if spike is not None else power)
        self.tick(10, power)
        return self.tick(10, energy=5 + energy)

    def learn(self):
        for power in (98, 100, 102):
            self.cycle(power)
        self.assertEqual(self.monitor.saved["baseline"]["power"][0], 100)

    def test_learning_requires_duration_and_cycles(self):
        self.config["days"] = 1
        for _ in range(3):
            self.cycle()
        self.assertFalse(self.monitor.saved["baseline"])
        self.tick(86400)
        self.cycle()
        self.assertTrue(self.monitor.saved["baseline"])

    def test_normal_variation_and_transient(self):
        self.learn()
        self.assertNotIn("deviation:power", self.cycle(104, spike=800))
        self.assertNotIn("deviation:power", self.cycle(96))

    def test_sudden_deviation_and_recovery(self):
        self.learn()
        self.assertEqual(self.cycle(160)["deviation:power"][0], "critical")
        self.assertNotIn("deviation:power", self.cycle())
        self.assertIn("recovered", [event["severity"] for event in self.monitor.saved["history"]])

    def test_gradual_deterioration_does_not_move_baseline(self):
        self.learn()
        for power in (105, 110, 115, 118, 118, 118, 118, 118, 118):
            issues = self.cycle(power)
        self.assertEqual(issues["deviation:power"][0], "warning")
        self.assertEqual(self.monitor.saved["baseline"]["power"][0], 100)

    def test_energy_cycle_delta(self):
        self.learn()
        self.assertAlmostEqual(self.monitor.saved["baseline"]["energy"][0], 0.01)
        self.assertIn("deviation:energy", self.cycle(energy=0.03))

    def test_hysteresis_and_driver_dropout(self):
        self.tick(0)
        self.tick(10, 20)
        self.tick(10, 7)
        self.assertTrue(self.monitor.running)
        self.assertIn("sensor:power", self.tick(10, None))
        self.assertIsNone(self.monitor.running)
        self.tick(10, 20)
        self.tick(40)
        self.assertFalse(self.monitor.saved["training"])

    def test_physical_alarms_operate_while_learning(self):
        issues = self.tick(0, high="on", leak="on")
        self.assertNotIn("physical:high", issues)
        self.assertEqual(issues["physical:leak"][0], "critical")
        issues = self.tick(20, high="on")
        self.assertEqual(issues["physical:high"][0], "critical")
        self.assertIn("float_conflict", issues)
        self.assertNotIn("physical:leak", issues)
        self.assertNotIn("physical:high", self.tick(10))

    def test_redundant_high_floats_keep_independent_alarm_delays(self):
        self.config["inputs"].append(
            {"entity": "backup_high", "role": "high", "polarity": "on", "delay": 60,
             "severity": "warning", "label": "Redundant high float"}
        )
        self.monitor = engine.Monitor(self.config)
        self.tick(0, high="on", backup_high="on")
        issues = self.tick(20, high="on", backup_high="on")
        self.assertEqual(issues["physical:high"][0], "critical")
        self.assertNotIn("physical:backup_high", issues)
        self.assertIn("float_conflict", issues)
        issues = self.tick(40, high="off", backup_high="on")
        self.assertNotIn("physical:high", issues)
        self.assertEqual(issues["physical:backup_high"][0], "warning")
        self.assertIn("float_conflict", issues)

    def test_level_correlation_and_sensor_failure(self):
        self.tick(0, level="off")
        self.assertIn("no_start", self.tick(20, level="off"))
        self.tick(10, 100, level="off")
        self.assertIn("no_clear", self.tick(20, 100, level="off"))
        self.assertNotIn("no_clear", self.tick(10, 100))
        self.assertIn("sensor:level", self.tick(10, 100, level=None))

    def test_restart_snapshot_and_independent_instances(self):
        self.learn()
        restored = engine.Monitor(self.config, json.loads(json.dumps(self.monitor.saved)))
        fresh = engine.Monitor(self.config)
        self.assertEqual(restored.saved["baseline"], self.monitor.saved["baseline"])
        self.assertFalse(fresh.saved["baseline"])

    def test_notification_transitions_reminders_and_recovery(self):
        alerts = {}
        warning = {"physical": ("warning", "Sensor active")}
        critical = {"physical": ("critical", "Sensor active")}
        self.assertEqual(engine.notification_due(alerts, warning, 0, 60), (True, False))
        self.assertEqual(engine.notification_due(alerts, warning, 59, 60), (False, False))
        self.assertEqual(engine.notification_due(alerts, warning, 60, 60), (True, False))
        self.assertEqual(engine.notification_due(alerts, critical, 61, 60), (True, False))
        self.assertEqual(engine.notification_due(alerts, {}, 62, 60), (True, True))
        self.assertEqual(engine.notification_due(alerts, {}, 122, 60), (False, False))

    def test_numeric_parser(self):
        for value in ("unknown", "unavailable", "nan", "inf", None, ""):
            self.assertIsNone(engine.numeric(value))
        self.assertEqual(engine.numeric("0.95"), 0.95)


class WindowTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "mode": "continuous", "days": 0, "windows": 3, "window_minutes": 1,
            "warning_percent": 20, "critical_percent": 50, "response": 10,
            "inputs": [
                {"entity": "temperature", "role": "numeric"},
                {"entity": "meter", "role": "energy"},
            ],
        }
        self.now = 0
        self.monitor = engine.Monitor(self.config)

    def window(self, temperature=20, start_meter=0, increase=1, reset=False):
        if self.now == 0:
            self.monitor.tick(0, {"temperature": temperature, "meter": start_meter})
        for index in range(1, 7):
            self.now += 10
            meter = start_meter + index * increase / 6
            if reset and index == 3:
                meter = 0
            issues = self.monitor.tick(self.now, {"temperature": temperature, "meter": meter})
        return issues

    def test_continuous_baseline_no_cycle_metrics_and_detects_deviation(self):
        for index in range(3):
            self.window(start_meter=index)
        self.assertEqual(self.monitor.saved["baseline"]["temperature"][0], 20)
        self.assertEqual(self.monitor.saved["baseline"]["meter"][0], 1)
        self.assertNotIn("runtime_seconds", self.monitor.saved["baseline"])
        self.assertNotIn("cycles_per_hour", self.monitor.saved["baseline"])
        self.assertIn("deviation:temperature", self.window(35, start_meter=3))
        self.assertEqual(self.monitor.saved["baseline"]["temperature"][0], 20)
        self.assertNotIn("deviation:temperature", self.window(20, start_meter=4))
        snapshot = json.loads(json.dumps(self.monitor.saved))
        self.assertEqual(engine.Monitor(self.config, snapshot).saved["baseline"], snapshot["baseline"])

    def test_missing_windows_and_energy_reset_do_not_train(self):
        for index in range(3):
            self.window(None, start_meter=index + 1, reset=True)
        self.assertFalse(self.monitor.saved["baseline"])
        self.now += 600
        issues = self.monitor.tick(self.now, {"temperature": None, "meter": None})
        self.assertTrue(self.monitor.unavailable)
        self.assertIn("sensor:temperature", issues)
        self.assertEqual(self.monitor.window_started, self.now)
        self.assertFalse(self.monitor.saved["training"])

    def test_sensor_only_without_numeric_learning_and_float_opt_in(self):
        self.config.update(mode="sensor_only", inputs=[
            {"entity": "low", "role": "level", "polarity": "on", "delay": 0,
             "severity": "warning", "label": "Operating float"},
            {"entity": "high", "role": "high", "polarity": "on", "delay": 0,
             "severity": "critical", "label": "High float"},
        ])
        monitor = engine.Monitor(self.config)
        self.assertFalse(monitor.requires_baseline)
        monitor.tick(0, {"low": "off", "high": "on"})
        issues = monitor.tick(15, {"low": "off", "high": "on"})
        self.assertIn("physical:high", issues)
        self.assertNotIn("float_conflict", issues)
        self.assertNotIn("no_start", issues)
        self.config["correlate_floats"] = True
        self.assertIn("float_conflict", monitor.tick(20, {"low": "off", "high": "on"}))


if __name__ == "__main__":
    unittest.main()
