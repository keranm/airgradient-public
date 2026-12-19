"""Setup, sensors and update-failure tests."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airgradient_public.const import (
    CONF_LOCATION_ID,
    CURRENT_MEASURES_URL,
    DOMAIN,
    pm25_to_aqi,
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
    assert pm25_to_aqi(600) == (500, "hazardous")
    assert pm25_to_aqi(-3) == (0, "good")
