"""Isolated live Core smoke test. Requires Home Assistant 2025.1.4."""
import asyncio
import shutil
from tempfile import TemporaryDirectory
from pathlib import Path
from homeassistant.bootstrap import async_from_config_dict
from homeassistant.core import HomeAssistant, callback
from homeassistant import loader

domain = "tugs_equipment"
status = "sensor.test_pump_diagnostic_status"

async def setup(config_dir):
    hass = HomeAssistant(config_dir)
    loader.async_setup(hass)
    assert await async_from_config_dict({"persistent_notification": {}}, hass)
    await hass.async_start()
    hass.states.async_set("sensor.test_power", "0")
    hass.states.async_set("binary_sensor.test_high", "off")
    await hass.async_block_till_done()
    return hass

async def option(hass, entry, step, values):
    flow = hass.config_entries.options
    result = await flow.async_init(entry.entry_id)
    result = await flow.async_configure(result["flow_id"], {"next_step_id": step})
    assert result["step_id"] == step, result
    result = await flow.async_configure(result["flow_id"], values)
    assert result["type"] == "create_entry", result
    await hass.async_block_till_done()

async def main(config_dir):
    hass = await setup(config_dir)
    deliveries = []
    @callback
    def notify(call):
        deliveries.append(call.data)
    hass.services.async_register("notify", "test_phone", notify)
    flow = hass.config_entries.flow
    result = await flow.async_init(domain, context={"source": "user"})
    assert result["type"] == "form", result
    result = await flow.async_configure(result["flow_id"], {"name": "Test Pump", "type": "sump_pump", "driver": "sensor.test_power", "start": 10, "stop": 5})
    assert result["type"] == "create_entry", result
    entry = result["result"]
    await hass.async_block_till_done()
    assert hass.states.get(status).state == "learning", hass.states.async_entity_ids()
    await option(hass, entry, "learning", {"days": 0, "cycles": 3, "settle": 0, "minimum_run": 1})
    await option(hass, entry, "add_input", {"entity": "binary_sensor.test_high", "role": "high", "label": "Test float", "polarity": "on", "delay": 0, "severity": "critical"})
    await option(hass, entry, "alerts", {"response": 0, "warning_percent": 20, "critical_percent": 50, "stale": 0, "reminder": 0, "notify": "notify.test_phone"})
    hass.states.async_set("binary_sensor.test_high", "on")
    await hass.async_block_till_done()
    assert hass.states.get(status).state == "critical"
    assert len(deliveries) == 1 and "Test float" in deliveries[-1]["message"], deliveries
    hass.states.async_set("binary_sensor.test_high", "off")
    await hass.async_block_till_done()
    assert hass.states.get(status).state == "learning"
    assert len(deliveries) == 2 and "cleared" in deliveries[-1]["message"], deliveries
    for _ in range(3):
        hass.states.async_set("sensor.test_power", "100")
        await asyncio.sleep(1.1)
        hass.states.async_set("sensor.test_power", "0")
        await asyncio.sleep(0.1)
    await asyncio.sleep(1.2)
    assert hass.states.get(status).state == "normal", hass.states.get(status)
    assert list(Path(config_dir, ".storage").glob("tugs_equipment.*"))
    await hass.async_stop()
    print("SETUP, OPTIONS, HIGH-WATER, NOTIFY SERVICE AND LEARNING PASSED", flush=True)

    hass = await setup(config_dir)
    assert hass.states.get(status).state == "normal", hass.states.get(status)
    entry = hass.config_entries.async_entries(domain)[0]
    await option(hass, entry, "reset", {"confirm": True})
    assert hass.states.get(status).state == "learning", hass.states.get(status)
    await hass.async_stop()
    print("RESTART PERSISTENCE AND CONFIRMED RESET PASSED", flush=True)

if __name__ == "__main__":
    source = Path(__file__).resolve().parents[1] / "custom_components"
    with TemporaryDirectory(prefix="tugs-ha-test-") as directory:
        shutil.copytree(source, Path(directory, "custom_components"), ignore=shutil.ignore_patterns("__pycache__"))
        asyncio.run(main(directory))

