"""Config flow: the nearest-location picker, the manual fallback, and errors."""

from __future__ import annotations

import aiohttp
import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.airgradient_public.config_flow import (
    nearest_locations,
    option_label,
)
from custom_components.airgradient_public.const import (
    ALL_LOCATIONS_URL,
    CONF_LOCATION_ID,
    CURRENT_MEASURES_URL,
    DOMAIN,
)

from .conftest import LOCATION_ID, MEASURES

HOME = (-35.07, 138.86)  # Mount Barker-ish; TinkAir is ~3 km away

LOCATIONS = [
    {**MEASURES},
    {
        "locationId": 2,
        "publicLocationName": "Adelaide CBD",
        "latitude": -34.93,
        "longitude": 138.60,
        "model": "O-1PST",
    },
    {
        "locationId": 3,
        "publicLocationName": "Chiang Mai school",
        "latitude": 18.96,
        "longitude": 98.92,
        "model": "I-9PSL",
    },
    {
        "locationId": 4,
        "publicLocationName": "No coordinates",
        "latitude": None,
        "longitude": None,
    },
]


@pytest.fixture(autouse=True)
def home(hass: HomeAssistant) -> None:
    hass.config.latitude, hass.config.longitude = HOME


async def _start(hass: HomeAssistant):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )


def _options(result) -> list[dict]:
    selector = result["data_schema"].schema["location"]
    return selector.config["options"]


async def test_picker_lists_nearest_first(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(ALL_LOCATIONS_URL, json=LOCATIONS)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    options = _options(result)
    assert [o["value"] for o in options] == [str(LOCATION_ID), "2", "3", "manual"]
    assert options[0]["label"].startswith("TinkAir (")
    assert "outdoor" in options[0]["label"]
    assert "indoor" in options[2]["label"]
    assert result["description_placeholders"] == {"count": "3", "total": "4"}


async def test_pick_creates_entry(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(ALL_LOCATIONS_URL, json=LOCATIONS)
    aioclient_mock.get(
        CURRENT_MEASURES_URL.format(location_id=LOCATION_ID), json=MEASURES
    )
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": str(LOCATION_ID)}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TinkAir"
    assert result["data"] == {CONF_LOCATION_ID: LOCATION_ID}
    assert result["result"].unique_id == str(LOCATION_ID)


async def test_picker_hides_configured_locations(
    hass: HomeAssistant, aioclient_mock
) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=str(LOCATION_ID)).add_to_hass(hass)
    aioclient_mock.get(ALL_LOCATIONS_URL, json=LOCATIONS)
    result = await _start(hass)
    assert str(LOCATION_ID) not in [o["value"] for o in _options(result)]


async def test_manual_choice_opens_id_form(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(ALL_LOCATIONS_URL, json=LOCATIONS)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"location": "manual"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"


@pytest.mark.parametrize(
    "failure",
    [
        {"exc": aiohttp.ClientError()},
        {"exc": TimeoutError()},
        {"json": {"not": "a list"}},
    ],
)
async def test_list_failure_falls_back_to_manual(
    hass: HomeAssistant, aioclient_mock, failure
) -> None:
    aioclient_mock.get(ALL_LOCATIONS_URL, **failure)
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "manual"


async def test_manual_unknown_id_explains_why(
    hass: HomeAssistant, aioclient_mock
) -> None:
    """Issue #1: an ID from the map that the public API doesn't serve."""
    aioclient_mock.get(ALL_LOCATIONS_URL, exc=aiohttp.ClientError())
    aioclient_mock.get(CURRENT_MEASURES_URL.format(location_id=37466), status=404)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOCATION_ID: 37466}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "not_public"}


async def test_manual_then_success(hass: HomeAssistant, aioclient_mock) -> None:
    aioclient_mock.get(ALL_LOCATIONS_URL, exc=aiohttp.ClientError())
    aioclient_mock.get(
        CURRENT_MEASURES_URL.format(location_id=LOCATION_ID), json=MEASURES
    )
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOCATION_ID: LOCATION_ID}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "TinkAir"


async def test_manual_duplicate_aborts(hass: HomeAssistant, aioclient_mock) -> None:
    MockConfigEntry(domain=DOMAIN, unique_id=str(LOCATION_ID)).add_to_hass(hass)
    aioclient_mock.get(ALL_LOCATIONS_URL, exc=aiohttp.ClientError())
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_LOCATION_ID: LOCATION_ID}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="1", data={CONF_LOCATION_ID: 1})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval_minutes": 10}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval_minutes": 10}


def test_nearest_ranking_and_label() -> None:
    ranked = nearest_locations(LOCATIONS, *HOME, exclude=set(), limit=2)
    assert [loc["locationId"] for _, loc in ranked] == [LOCATION_ID, 2]
    assert 2 < ranked[0][0] < 5
    assert option_label(3.24, LOCATIONS[0]) == "TinkAir (3.2 km, outdoor)"
    assert (
        option_label(12.6, {"locationId": 9, "locationName": "Shed", "offline": True})
        == "Shed (13 km, offline)"
    )
