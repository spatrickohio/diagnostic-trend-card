"""Expose diagnosis and event history for automations and dashboards."""
from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([DiagnosticStatus(entry)])


class DiagnosticStatus(SensorEntity):
    _attr_should_poll = False

    def __init__(self, entry):
        self.entry = entry
        self.monitor = entry.runtime_data
        self._attr_unique_id = entry.entry_id
        self._attr_name = f"{entry.title} diagnostic status"
        self._attr_icon = "mdi:chart-line"

    async def async_added_to_hass(self):
        self.async_on_remove(async_dispatcher_connect(
            self.hass, f"{DOMAIN}.{self.entry.entry_id}", self.async_write_ha_state
        ))

    @property
    def native_value(self):
        issues = self.monitor.issues
        if any(severity == "critical" for severity, _ in issues.values()):
            return "critical"
        if self.monitor.unavailable:
            return "monitoring_unavailable"
        if issues:
            return "warning"
        return "normal" if self.monitor.saved["baseline"] or not self.monitor.requires_baseline else "learning"

    @property
    def extra_state_attributes(self):
        return {
            "running": self.monitor.running,
            "mode": self.monitor.mode,
            "baseline_ready": bool(self.monitor.saved["baseline"]),
            "conditions": [message for _, message in self.monitor.issues.values()],
            "history": self.monitor.saved["history"][-10:],
        }
