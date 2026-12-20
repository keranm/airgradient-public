"""Data update coordinator for AirGradient Public Location."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    ALL_LOCATIONS_URL,
    CONF_LOCATION_ID,
    CONF_SCAN_INTERVAL_MINUTES,
    CURRENT_MEASURES_URL,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    ISSUE_LOCATION_GONE,
    MAP_URL,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
# The full list is ~1.6 MB; give a slow link longer.
LIST_TIMEOUT = aiohttp.ClientTimeout(total=60)


class InvalidResponse(Exception):
    """The API answered, but not with the shape we expect."""


async def async_fetch_current_measures(
    hass: HomeAssistant, location_id: int
) -> dict[str, Any]:
    """Fetch the current measures for a public location.

    Raises aiohttp.ClientResponseError on HTTP errors (404 = unknown location).
    """
    session = async_get_clientsession(hass)
    url = CURRENT_MEASURES_URL.format(location_id=location_id)
    async with session.get(url, timeout=REQUEST_TIMEOUT) as resp:
        resp.raise_for_status()
        data = await resp.json()
    if not isinstance(data, dict):
        raise InvalidResponse(f"Unexpected response for location {location_id}")
    return data


async def async_fetch_locations(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Fetch every location the public API serves, current measures included."""
    session = async_get_clientsession(hass)
    async with session.get(ALL_LOCATIONS_URL, timeout=LIST_TIMEOUT) as resp:
        resp.raise_for_status()
        data = await resp.json()
    if not isinstance(data, list):
        raise InvalidResponse("Unexpected response for the location list")
    return [loc for loc in data if isinstance(loc, dict) and "locationId" in loc]


class AirGradientPublicCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the AirGradient public world API for one location."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        minutes = entry.options.get(
            CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
        )
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}-{entry.data[CONF_LOCATION_ID]}",
            config_entry=entry,
            update_interval=timedelta(minutes=minutes),
        )
        self.location_id: int = entry.data[CONF_LOCATION_ID]
        self._issue_id = ISSUE_LOCATION_GONE.format(location_id=self.location_id)

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await async_fetch_current_measures(self.hass, self.location_id)
        except aiohttp.ClientResponseError as err:
            if err.status == 404:
                self._raise_location_gone()
            raise UpdateFailed(f"Error fetching AirGradient data: {err}") from err
        except (aiohttp.ClientError, TimeoutError, InvalidResponse) as err:
            raise UpdateFailed(f"Error fetching AirGradient data: {err}") from err
        ir.async_delete_issue(self.hass, DOMAIN, self._issue_id)
        return data

    def _raise_location_gone(self) -> None:
        """A 404 is not a blip: the owner took the location off the public API.

        Without this the entities just go unavailable and the only trace is a
        log line. The issue clears itself if the location comes back.
        """
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            self._issue_id,
            is_fixable=False,
            is_persistent=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="location_gone",
            translation_placeholders={
                "name": self.config_entry.title,
                "location_id": str(self.location_id),
                "map_url": MAP_URL,
            },
        )
