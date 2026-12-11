"""Set up independent equipment monitors."""
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from copy import deepcopy
from datetime import timedelta
import logging

from .engine import Monitor, notification_due, numeric

DOMAIN = "tugs_equipment"
LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]


async def async_setup_entry(hass, entry):
    settings = {**entry.data, **entry.options}
    settings["inputs"] = [item for item in settings["inputs"] if not item.get("disabled")]
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
    saved = await store.async_load() or {}
    if saved.get("revision") != settings.get("revision"):
        saved = {"revision": settings.get("revision"), "history": saved.get("history", []), "alerts": saved.get("alerts", {})}
    monitor = Monitor(settings, saved)
    entry.runtime_data = monitor
    inputs = {item["entity"]: item for item in settings["inputs"]}
    entities = set(inputs)
    if monitor.mode == "cyclic":
        entities.add(settings["driver"])
    notification_id = f"{DOMAIN}_{entry.entry_id}"
    alerts = monitor.saved["alerts"]

    def update(now):
        before = deepcopy(monitor.saved)
        timestamp = now.timestamp()
        values = {}
        for entity in entities:
            state = hass.states.get(entity)
            value = None
            if state is not None:
                reported = getattr(state, "last_reported", None) or state.last_updated
                stale = settings["stale"]
                if not stale or timestamp - reported.timestamp() <= stale:
                    if inputs.get(entity, {}).get("role", "numeric") in ("numeric", "energy"):
                        value = numeric(state.state)
                    elif state.state in ("on", "off"):
                        value = state.state
            values[entity] = value
        issues = monitor.tick(timestamp, values)
        send, recovery = notification_due(alerts, issues, timestamp, settings["reminder"] * 60)
        if send:
            hass.async_create_task(notify(issues, recovery))
        if before != monitor.saved:
            store.async_delay_save(lambda: monitor.saved, 1)
        from homeassistant.helpers.dispatcher import async_dispatcher_send
        async_dispatcher_send(hass, f"{DOMAIN}.{entry.entry_id}")

    async def notify(issues, recovery):
        from homeassistant.components import persistent_notification
        message = "\n".join(f"{severity.title()} — {text}" for severity, text in issues.values())
        if message:
            persistent_notification.async_create(hass, message, entry.title, notification_id)
        else:
            persistent_notification.async_dismiss(hass, notification_id)
            message = "Previously reported conditions have cleared."
        service = settings.get("notify")
        if service and (issues or recovery):
            try:
                domain, name = service.split(".", 1)
                if domain == "notify":
                    await hass.services.async_call(domain, name, {"title": entry.title, "message": message}, blocking=True)
            except Exception:
                LOGGER.warning("Mobile notification failed for %s", entry.title, exc_info=True)

    from homeassistant.core import callback

    @callback
    def on_timer(now):
        update(now)

    @callback
    def on_state(_event):
        update(dt_util.utcnow())

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if entities:
        entry.async_on_unload(async_track_state_change_event(hass, entities, on_state))
    entry.async_on_unload(async_track_time_interval(hass, on_timer, timedelta(seconds=10)))
    entry.async_on_unload(entry.add_update_listener(_reload))
    on_timer(dt_util.utcnow())
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass, entry):
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
