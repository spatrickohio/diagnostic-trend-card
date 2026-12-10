"""Visual setup and management for each equipment monitor."""
from uuid import uuid4

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from . import DOMAIN

TEMPLATES = {
    "sump_pump": 30, "well_pump": 30, "refrigerator": 180,
    "freezer": 180, "hvac": 120, "motor": 45, "custom": 45,
}
EQUIPMENT_TYPES = {
    "sump_pump": "Sump pump", "well_pump": "Well pump",
    "refrigerator": "Refrigerator", "freezer": "Freezer",
    "hvac": "HVAC equipment", "motor": "General motor", "custom": "Custom equipment",
}
ROLES = {
    "numeric": "Numeric operating reading", "energy": "Cumulative energy meter",
    "level": "Operating-level float", "high": "High-level float",
    "leak": "Floor leak detector", "alarm": "Other binary alarm",
}


def choice(options):
    if isinstance(options, dict):
        options = [{"value": value, "label": label} for value, label in options.items()]
    return selector.SelectSelector(selector.SelectSelectorConfig(options=list(options)))


def number(low, high, step=1):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=low, max=high, step=step, mode=selector.NumberSelectorMode.BOX
    ))


def entity(domain):
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


def fields(spec, values):
    return vol.Schema({
        vol.Required(key, default=values[key]) if key in values else vol.Required(key): field
        for key, field in spec.items()
    })


def equipment(values):
    return fields({
        "name": selector.TextSelector(), "type": choice(EQUIPMENT_TYPES),
        "driver": entity("sensor"), "start": number(0.001, 10000000, "any"),
        "stop": number(0, 10000000, "any"),
    }, values)


DEFAULTS = {
    "days": 7, "cycles": 12, "settle": 10, "minimum_run": 35, "response": 60,
    "warning_percent": 20, "critical_percent": 50, "stale": 0, "reminder": 60,
    "notify": "",
}


def valid_equipment(values):
    return bool(values["name"].strip() and values["stop"] < values["start"])


class EquipmentFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            if valid_equipment(user_input):
                settings = {**DEFAULTS, **user_input, "inputs": [], "revision": uuid4().hex}
                settings["minimum_run"] = TEMPLATES[user_input["type"]]
                return self.async_create_entry(title=user_input["name"].strip(), data=settings)
            errors["base"] = "invalid_equipment"
        return self.async_show_form(step_id="user", data_schema=equipment(user_input or {"type": "sump_pump"}), errors=errors)

    @staticmethod
    def async_get_options_flow(config_entry):
        return EquipmentOptions()


class EquipmentOptions(config_entries.OptionsFlow):
    @property
    def settings(self):
        return {**self.config_entry.data, **self.config_entry.options}

    def save(self, changes, relearn=False):
        settings = {**self.settings, **changes}
        if relearn:
            settings["revision"] = uuid4().hex
        return self.async_create_entry(title="", data=settings)

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=[
            "equipment", "add_input", "toggle_input", "remove_input", "learning", "alerts", "reset",
        ])

    async def async_step_equipment(self, user_input=None):
        errors = {}
        if user_input is not None:
            if valid_equipment(user_input) and all(
                item["entity"] != user_input["driver"] for item in self.settings["inputs"]
            ):
                self.hass.config_entries.async_update_entry(self.config_entry, title=user_input["name"].strip())
                relearn = any(user_input[key] != self.settings[key] for key in ("driver", "start", "stop"))
                return self.save(user_input, relearn)
            errors["base"] = "invalid_equipment"
        return self.async_show_form(step_id="equipment", data_schema=equipment(user_input or self.settings), errors=errors)

    async def async_step_add_input(self, user_input=None):
        errors = {}
        inputs = self.settings["inputs"]
        if user_input is not None:
            physical = user_input["role"] not in ("numeric", "energy")
            prefix = "binary_sensor." if physical else "sensor."
            known = {self.settings["driver"], *(item["entity"] for item in inputs)}
            unique_role = user_input["role"] not in ("level", "high") or all(
                item["role"] != user_input["role"] for item in inputs
            )
            if unique_role and user_input["entity"].startswith(prefix) and user_input["entity"] not in known and len(inputs) < 24:
                user_input["label"] = user_input["label"].strip() or user_input["entity"]
                if user_input["severity"] == "role_default":
                    user_input["severity"] = "critical" if user_input["role"] in ("high", "leak") else "warning"
                return self.save({"inputs": [*inputs, user_input]}, not physical)
            errors["base"] = "invalid_input"
        schema = fields({
            "entity": entity(["sensor", "binary_sensor"]), "role": choice(ROLES),
            "label": selector.TextSelector(), "polarity": choice(["on", "off"]),
            "delay": number(0, 86400), "severity": choice({"role_default": "Use role default", "warning": "Warning", "critical": "Critical"}),
        }, user_input or {"role": "numeric", "label": "", "polarity": "on", "delay": 0, "severity": "role_default"})
        return self.async_show_form(step_id="add_input", data_schema=schema, errors=errors)

    async def async_step_toggle_input(self, user_input=None):
        inputs = self.settings["inputs"]
        if not inputs:
            return self.async_abort(reason="no_inputs")
        if user_input is not None:
            selected = next(item for item in inputs if item["entity"] == user_input["entity"])
            changed = {**selected, "disabled": not selected.get("disabled", False)}
            return self.save(
                {"inputs": [changed if item == selected else item for item in inputs]},
                selected["role"] in ("numeric", "energy"),
            )
        options = [
            {"value": item["entity"],
             "label": f"{item['label']} ({'disabled' if item.get('disabled') else 'enabled'})"}
            for item in inputs
        ]
        return self.async_show_form(step_id="toggle_input", data_schema=fields({"entity": choice(options)}, {}))

    async def async_step_remove_input(self, user_input=None):
        inputs = self.settings["inputs"]
        if not inputs:
            return self.async_abort(reason="no_inputs")
        if user_input is not None:
            removed = next(item for item in inputs if item["entity"] == user_input["entity"])
            return self.save({"inputs": [item for item in inputs if item != removed]}, removed["role"] in ("numeric", "energy"))
        return self.async_show_form(step_id="remove_input", data_schema=fields({
            "entity": choice([{"value": item["entity"], "label": item["label"]} for item in inputs]),
        }, {}))

    async def async_step_learning(self, user_input=None):
        errors = {}
        if user_input is not None:
            if user_input["settle"] < user_input["minimum_run"]:
                relearn = any(user_input[key] != self.settings[key] for key in user_input)
                return self.save(user_input, relearn)
            errors["base"] = "invalid_learning"
        return self.async_show_form(step_id="learning", errors=errors, data_schema=fields({
            "days": number(0, 90), "cycles": number(3, 256), "settle": number(0, 3600),
            "minimum_run": number(1, 86400),
        }, user_input or self.settings))

    async def async_step_alerts(self, user_input=None):
        services = [""] + sorted(f"notify.{name}" for name in self.hass.services.async_services().get("notify", {}) if name != "send_message")
        choices = [{"value": service, "label": service or "Home Assistant only"} for service in services]
        errors = {}
        if user_input is not None:
            if user_input["warning_percent"] < user_input["critical_percent"]:
                return self.save(user_input)
            errors["base"] = "invalid_alerts"
        values = user_input or {**self.settings, "notify": self.settings["notify"] if self.settings["notify"] in services else ""}
        return self.async_show_form(step_id="alerts", errors=errors, data_schema=fields({
            "response": number(0, 86400), "warning_percent": number(1, 499),
            "critical_percent": number(2, 500), "stale": number(0, 86400),
            "reminder": number(0, 1440), "notify": choice(choices),
        }, values))

    async def async_step_reset(self, user_input=None):
        if user_input is not None and user_input.get("confirm"):
            return self.save({}, True)
        return self.async_show_form(step_id="reset", data_schema=fields({
            "confirm": selector.BooleanSelector(),
        }, {"confirm": False}))
