"""Setup, sensors and update-failure tests."""

from __future__ import annotations

from pathlib import Path

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airgradient_public.const import (
    CONF_LOCATION_ID,
    CURRENT_MEASURES_URL,
    DOMAIN,
    pm25_to_aqi,
)
from custom_components.airgradient_public.diagnostics import (
    async_get_config_entry_diagnostics,
)

from .conftest import LOCATION_ID, MEASURES

URL = CURRENT_MEASURES_URL.format(location_id=LOCATION_ID)


def _entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=str(LOCATION_ID),
        title="TinkAir",
        data={CONF_LOCATION_ID: LOCATION_ID},
    )


async def test_setup_creates_sensors(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(URL, json=MEASURES)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    pm25 = hass.states.get("sensor.tinkair_pm2_5")
    assert pm25 is not None
    assert pm25.state == "3.0"
    assert pm25.attributes["unit_of_measurement"] in ("µg/m³", "μg/m³")

    co2 = hass.states.get("sensor.tinkair_carbon_dioxide")
    assert co2.state == "405"
    assert co2.attributes["unit_of_measurement"] == "ppm"

    aqi = hass.states.get("sensor.tinkair_air_quality_index")
    assert aqi.state == "17"
    assert aqi.attributes["category"] == "good"

    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_non_object_response_retries(hass: HomeAssistant, aioclient_mock) -> None:
    """A null / list body must not crash the sensors; setup retries instead."""
    aioclient_mock.get(URL, json=[1, 2, 3])
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


def test_aqi_breakpoints() -> None:
    assert pm25_to_aqi(0) == (0, "good")
    assert pm25_to_aqi(9.0) == (50, "good")
    assert pm25_to_aqi(9.04) == (50, "good")
    assert pm25_to_aqi(9.1) == (51, "moderate")
    assert pm25_to_aqi(35.4) == (100, "moderate")
    assert pm25_to_aqi(55.5) == (151, "unhealthy")
    assert pm25_to_aqi(225.5) == (301, "hazardous")
    assert pm25_to_aqi(250) == (350, "hazardous")
    assert pm25_to_aqi(325.4) == (500, "hazardous")
    assert pm25_to_aqi(600) == (500, "hazardous")
    assert pm25_to_aqi(-3) == (0, "good")


async def test_location_gone_raises_and_clears_repair(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """A 404 means the location left the public API: say so in Repairs."""
    aioclient_mock.get(URL, json=MEASURES)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    issue_id = f"location_gone_{LOCATION_ID}"

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, status=404)
    await coordinator.async_refresh()
    issue = ir.async_get(hass).async_get_issue(DOMAIN, issue_id)
    assert issue is not None
    assert issue.translation_key == "location_gone"
    assert issue.translation_placeholders["name"] == "TinkAir"
    assert hass.states.get("sensor.tinkair_pm2_5").state == "unavailable"

    aioclient_mock.clear_requests()
    aioclient_mock.get(URL, json=MEASURES)
    await coordinator.async_refresh()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert hass.states.get("sensor.tinkair_pm2_5").state == "3.0"


async def test_other_errors_raise_no_repair(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(URL, status=503)
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, f"location_gone_{LOCATION_ID}")
        is None
    )


async def test_removing_entry_clears_repair(
    hass: HomeAssistant, aioclient_mock
) -> None:
    aioclient_mock.get(URL, status=404)
    entry = _entry()
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"location_gone_{LOCATION_ID}")
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert (
        ir.async_get(hass).async_get_issue(DOMAIN, f"location_gone_{LOCATION_ID}")
        is None
    )


async def test_diagnostics(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(URL, json=MEASURES)
    entry = _entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["entry"]["data"] == {CONF_LOCATION_ID: LOCATION_ID}
    assert diag["data"]["pm02"] == 3.0
    assert diag["last_update_success"] is True


def test_bundled_card_is_the_generated_copy() -> None:
    """The www/ copy must come from script/sync_card.py, never hand edits."""
    card = (
        Path(__file__).parent.parent
        / "custom_components/airgradient_public/www/airgradient-map-card.js"
    ).read_text(encoding="utf-8")
    assert card.startswith("// Generated by script/sync_card.py from ")
    assert "const BUNDLED = true;" in card
    assert "const BUNDLED = false;" not in card
