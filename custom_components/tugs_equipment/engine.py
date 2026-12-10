"""Equipment condition monitoring independent of Home Assistant."""
import math
from statistics import median

MAX_CYCLES = 256


def numeric(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (ValueError, TypeError, OverflowError):
        return None


class Monitor:
    def __init__(self, config, saved=None):
        self.config = config
        self.mode = config.get("mode", "cyclic")
        self.window_started = None
        self.window_samples = {}
        self.window_energy = {}
        self.has_readings = False
        self.saved = saved or {}
        self.saved.setdefault("history", [])
        self.saved.setdefault("training", [])
        self.saved.setdefault("baseline", {})
        self.saved.setdefault("trend", {})
        self.saved.setdefault("deviations", {})
        self.saved.setdefault("alerts", {})
        self.active_since = {}
        self.started = None
        self.previous_start = None
        self.period = None
        self.running = None
        self.samples = {}
        self.energy_start = {}
        self.roles = {spec["entity"]: spec["role"] for spec in config["inputs"]}
        self.issues = {}
        self.last_sample = None

    def tick(self, now, readings):
        """Consume fresh readings keyed by entity ID, using None for bad data."""
        cfg = self.config
        data = self.saved
        data.setdefault("learning_since", now)
        issues = {}
        for entity, value in readings.items():
            if value is None:
                issues[f"sensor:{entity}"] = ("warning", f"Sensor unavailable, stale or invalid: {entity}")
        self.has_readings = any(value is not None for value in readings.values())
        if self.mode == "cyclic":
            self.track_cycles(now, readings)
        else:
            self.track_window(now, readings)
        active = {}
        high_correlation_due = False
        for spec in cfg["inputs"]:
            role = spec["role"]
            if role in ("numeric", "energy"):
                continue
            entity = spec["entity"]
            value = readings[entity]
            if value is not None and value == spec["polarity"]:
                since = self.active_since.setdefault(entity, now)
                if role == "level":
                    active[role] = since
                if role == "high" and now - since >= max(cfg["response"], spec["delay"]):
                    high_correlation_due = True
                if now - since >= spec["delay"] and role != "level":
                    issues[f"physical:{entity}"] = (spec["severity"], f"{spec['label']} is active")
            else:
                self.active_since.pop(entity, None)
                if role == "level" and value is not None:
                    active.setdefault(f"{role}_clear", now)
        correlate = cfg.get("correlate_floats", False)
        if correlate and self.mode == "cyclic" and "level" in active:
            since = active["level"]
            level = next(item for item in cfg["inputs"] if item["role"] == "level")
            delay = max(cfg["response"], level["delay"])
            if self.running is False and now - since >= delay:
                issues["no_start"] = (level["severity"], "Operating level remains active. Equipment may not have started.")
            overlap = now - max(since, self.started if self.started is not None else since)
            if self.running and overlap >= delay:
                issues["no_clear"] = (level["severity"], "Operating level remains active while equipment runs.")
        if correlate and high_correlation_due and "level_clear" in active:
            issues["float_conflict"] = ("warning", "Float states disagree. Check float positioning and communication.")
        runtime = data["baseline"].get("runtime_seconds")
        if runtime and self.started is not None and self.running:
            center, scale = runtime
            deviation = (now - self.started - center) / scale
            if deviation >= cfg["warning_percent"] / 100:
                severity = "critical" if deviation >= cfg["critical_percent"] / 100 else "warning"
                issues["extended_runtime"] = (severity, "Possible abnormal condition: current runtime exceeds the learned range.")
        issues.update({f"deviation:{key}": tuple(value) for key, value in data["deviations"].items()})
        if issues != self.issues:
            for key in self.issues.keys() | issues.keys():
                if self.issues.get(key) != issues.get(key):
                    severity, message = issues.get(key, ("recovered", self.issues.get(key, ("", ""))[1]))
                    data["history"].append({"time": now, "key": key, "severity": severity, "message": message})
            del data["history"][:-100]
            self.issues = issues
        return issues

    def track_cycles(self, now, readings):
        cfg = self.config
        driver = readings[cfg["driver"]]
        if driver is None:
            self.started = self.previous_start = self.running = self.period = None
            self.samples.clear()
        else:
            running = driver >= (cfg["stop"] if self.running else cfg["start"])
            if running and self.running is False:
                self.started = now
                self.period = now - self.previous_start if self.previous_start is not None else None
                self.previous_start = now
                self.last_sample = None
                self.energy_start = {entity: readings[entity] for entity, role in self.roles.items() if role == "energy"}
            elif not running and self.started is not None:
                self.finish_cycle(now, readings)
                self.started = None
                self.samples.clear()
            self.running = running
            if self.started is not None and now - self.started >= cfg["settle"]:
                if self.last_sample is None or now - self.last_sample >= 10:
                    self.last_sample = now
                    for entity, value in readings.items():
                        if isinstance(value, (int, float)) and self.roles.get(entity) != "energy":
                            points = self.samples.setdefault(entity, [])
                            points.append(value)
                            if len(points) > MAX_CYCLES:
                                del points[0]
    @property
    def requires_baseline(self):
        return self.mode == "cyclic" or any(role in ("numeric", "energy") for role in self.roles.values())

    @property
    def unavailable(self):
        return self.running is None if self.mode == "cyclic" else not self.has_readings

    def track_window(self, now, readings):
        """Compare complete equal-duration observation windows without cycle metrics."""
        if not self.requires_baseline:
            return
        interval = self.config.get("window_minutes", 15) * 60
        restart = (self.last_sample is None or now - self.last_sample > 25
                   or now - self.window_started > interval + 25)
        if restart:
            self.window_started = now
            self.window_samples.clear()
            self.window_energy = {
                entity: (readings.get(entity), readings.get(entity))
                for entity, role in self.roles.items() if role == "energy"
            }
        else:
            for entity, (first, previous) in self.window_energy.items():
                value = readings.get(entity)
                valid = value is not None and previous is not None and value >= previous
                self.window_energy[entity] = (first if valid else None, value)
        if self.last_sample is not None and not restart and now - self.last_sample < 10:
            return
        self.last_sample = now
        for entity, role in self.roles.items():
            if role == "numeric":
                self.window_samples.setdefault(entity, []).append(readings.get(entity))
        if now - self.window_started < interval:
            return
        summary = {}
        minimum = max(3, math.ceil(interval / 10 * 0.8))
        for entity, samples in self.window_samples.items():
            valid = [value for value in samples if value is not None]
            if len(valid) >= minimum:
                summary[entity] = median(valid)
        for entity, (first, last) in self.window_energy.items():
            if first is not None and last is not None:
                summary[entity] = (last - first) * interval / (now - self.window_started)
        self.window_started = now
        self.window_samples.clear()
        self.window_energy = {entity: (last, last) for entity, (_, last) in self.window_energy.items()}
        if summary:
            self.compare(now, summary, self.config.get("windows", 12))

    def finish_cycle(self, now, readings):
        cfg = self.config
        duration = now - self.started
        if duration < cfg["minimum_run"]:
            return
        cycle = {"runtime_seconds": duration}
        if self.period:
            cycle["cycles_per_hour"] = 3600 / self.period
        for entity, points in self.samples.items():
            if len(points) >= 3:
                cycle[entity] = median(points)
        for entity, first in self.energy_start.items():
            last = readings[entity]
            if first is not None and last is not None and last >= first:
                cycle[entity] = last - first
        self.compare(now, cycle, cfg["cycles"])

    def compare(self, now, summary, observations):
        cfg = self.config
        data = self.saved
        pending = summary.keys() - data["baseline"].keys()
        if pending:
            training = data["training"]
            training.append({key: summary[key] for key in pending})
            del training[:-MAX_CYCLES]
            if len(training) < observations or now - data["learning_since"] < cfg["days"] * 86400:
                candidates = set()
            else:
                candidates = set().union(*(item.keys() for item in training))
            for key in candidates:
                values = [item[key] for item in training if key in item]
                required = min(6, max(3, observations - 1)) if self.mode == "cyclic" else observations
                if len(values) >= required:
                    center = median(values)
                    noise = median(abs(value - center) for value in values)
                    data["baseline"][key] = [center, max(0.01, abs(center), 6 * noise)]
            for item in training:
                for key in item.keys() & data["baseline"].keys():
                    del item[key]
            training[:] = [item for item in training if item]
        for key, value in summary.items():
            if key not in data["baseline"]:
                continue
            center, scale = data["baseline"][key]
            difference = (value - center) / scale
            trend = data["trend"].get(key, 0) * 0.8 + difference * 0.2
            data["trend"][key] = trend
            deviation = max(abs(difference), abs(trend) * 1.5)
            if deviation >= cfg["warning_percent"] / 100:
                severity = "critical" if deviation >= cfg["critical_percent"] / 100 else "warning"
                data["deviations"][key] = [severity, f"Possible abnormal condition: {key} differs from its learned baseline."]
            else:
                data["deviations"].pop(key, None)


def notification_due(alerts, issues, timestamp, interval):
    """Record transitions and return whether a notification and recovery are due."""
    current = {key: severity for key, (severity, _) in issues.items()}
    previous = alerts.get("active", {})
    changed = current != previous
    reminder = bool(current and interval and timestamp - alerts.get("sent", 0) >= interval)
    if changed or reminder:
        alerts.update(active=current, sent=timestamp)
        return True, bool(previous) and not current
    return False, False
