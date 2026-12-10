"""Headless runtime smoke test for isolated Home Assistant installations."""
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from homeassistant import loader
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import HomeAssistant, callback

DOMAIN = "tugs_equipment"
STATUS = "sensor.test_pump_diagnostic_status"


async def wait_for(check):
    async with asyncio.timeout(6):
        while not check():
            await asyncio.sleep(0.02)


@asynccontextmanager
async def instance(config_dir):
    hass = HomeAssistant(config_dir)
    loader.async_setup(hass)
    hass.config.skip_pip = True
    assert await async_from_config_dict({"persistent_notification": {}}, hass)
    hass.states.async_set("sensor.test_power", "0")
    hass.states.async_set("binary_sensor.test_high", "off")
    hass.states.async_set("binary_sensor.test_backup", "off")
    await hass.async_start()
    try:
        yield hass
    finally:
        await hass.async_stop()


async def option(hass, entry, step, values):
    previous = entry.runtime_data
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": step})
    assert result["step_id"] == step, result
    result = await flow.async_configure(result["flow_id"], values)
    assert result["type"] == "create_entry", result
    await wait_for(lambda: entry.state.value == "loaded" and entry.runtime_data is not previous)


async def add_monitor(hass, mode, data):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": "user"})
    result = await flow.async_configure(result["flow_id"], {"mode": mode})
    assert result["step_id"] == "equipment", result
    result = await flow.async_configure(result["flow_id"], data)
    assert result["type"] == "create_entry", result
    entry = result["result"]
    await wait_for(lambda: entry.state.value == "loaded")
    return entry


def state_is(hass, entity, expected):
    state = hass.states.get(entity)
    return state is not None and state.state == expected


async def main(config_dir):
    async with instance(config_dir) as hass:
        deliveries = []

        @callback
        def notify(call):
            deliveries.append(call.data)

        hass.services.async_register("notify", "test_phone", notify)
        entry = await add_monitor(hass, "cyclic", {
            "name": "Test Pump", "type": "sump_pump", "driver": "sensor.test_power", "start": 10, "stop": 5,
        })
        await wait_for(lambda: state_is(hass, STATUS, "learning"))
        await option(hass, entry, "learning", {"days": 0, "cycles": 3, "settle": 0, "minimum_run": 1})
        await option(hass, entry, "add_input", {
            "entity": "binary_sensor.test_high", "role": "high", "label": "Test float",
            "polarity": "on", "delay": 0, "severity": "critical",
        })
        await option(hass, entry, "add_input", {
            "entity": "binary_sensor.test_backup", "role": "high", "label": "Backup float",
            "polarity": "on", "delay": 15, "severity": "warning",
        })
        await option(hass, entry, "alerts", {
            "correlate_floats": False, "response": 0, "warning_percent": 20,
            "critical_percent": 50, "stale": 0, "reminder": 0, "notify": "notify.test_phone",
        })
        hass.states.async_set("binary_sensor.test_high", "on")
        await wait_for(lambda: state_is(hass, STATUS, "critical") and len(deliveries) == 1)
        assert "Test float" in deliveries[-1]["message"]
        hass.states.async_set("binary_sensor.test_high", "off")
        await wait_for(lambda: state_is(hass, STATUS, "learning") and len(deliveries) == 2)
        assert "cleared" in deliveries[-1]["message"]

        continuous = await add_monitor(hass, "continuous", {"name": "Test Fan", "type": "motor"})
        fan_status = "sensor.test_fan_diagnostic_status"
        await wait_for(lambda: state_is(hass, fan_status, "monitoring_unavailable"))
        await option(hass, continuous, "add_input", {
            "entity": "sensor.test_power", "role": "numeric", "label": "Fan power",
            "polarity": "on", "delay": 0, "severity": "warning",
        })
        await wait_for(lambda: state_is(hass, fan_status, "learning"))

        physical = await add_monitor(hass, "sensor_only", {"name": "Test Zone", "type": "custom"})
        zone_status = "sensor.test_zone_diagnostic_status"
        await option(hass, physical, "add_input", {
            "entity": "binary_sensor.test_high", "role": "alarm", "label": "Test alarm",
            "polarity": "on", "delay": 0, "severity": "critical",
        })
        await wait_for(lambda: state_is(hass, zone_status, "normal"))
        hass.states.async_set("binary_sensor.test_high", "on")
        await wait_for(lambda: state_is(hass, zone_status, "critical"))
        assert state_is(hass, fan_status, "learning")
        hass.states.async_set("binary_sensor.test_high", "off")
        await wait_for(lambda: state_is(hass, zone_status, "normal"))

        for _ in range(3):
            hass.states.async_set("sensor.test_power", "100")
            await asyncio.sleep(1.1)
            hass.states.async_set("sensor.test_power", "0")
            await asyncio.sleep(0.1)
        await wait_for(lambda: state_is(hass, STATUS, "normal"))
        store_file = Path(config_dir, ".storage", f"{DOMAIN}.{entry.entry_id}")
        await wait_for(store_file.exists)
        # Emulate the persisted V12 entry that lacks an explicit method.
        def legacy(values):
            return {key: value for key, value in values.items() if key not in
                    ("mode", "correlate_floats", "windows", "window_minutes")}
        hass.config_entries.async_update_entry(entry, data=legacy(entry.data), options=legacy(entry.options))
        await asyncio.sleep(1.2)
        print("CYCLIC, DRIVER-FREE SETUP, INDEPENDENT ENTRIES AND HEADLESS ALERTS PASSED", flush=True)

    async with instance(config_dir) as hass:
        await wait_for(lambda: state_is(hass, STATUS, "normal"))
        entry = next(item for item in hass.config_entries.async_entries(DOMAIN) if item.title == "Test Pump")
        assert entry.runtime_data.mode == "cyclic"
        await option(hass, entry, "reset", {"confirm": True})
        await wait_for(lambda: state_is(hass, STATUS, "learning"))
        print("LEGACY BASELINE RESTORATION AFTER RESTART AND CONFIRMED RESET PASSED", flush=True)


if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1] / "custom_components"
    with TemporaryDirectory(prefix="tugs-ha-test-") as directory:
        shutil.copytree(source, Path(directory, "custom_components"), ignore=shutil.ignore_patterns("__pycache__"))
        asyncio.run(main(directory))
