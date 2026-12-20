"""Config flow for AirGradient Public Location.

Setup opens on a picker of the public locations nearest the Home Assistant
home location, built from the API's full list. Copying an ID off the map is
the fallback, and the old way, which failed for a reason users couldn't see:
the map shows many sensors the public API doesn't serve (issue #1).
"""

from __future__ import annotations

from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from homeassistant.util.location import distance

from .const import (
    CONF_LOCATION_ID,
    CONF_SCAN_INTERVAL_MINUTES,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MAP_URL,
    MAX_SCAN_INTERVAL_MINUTES,
    MIN_SCAN_INTERVAL_MINUTES,
    PICKER_SIZE,
)
from .coordinator import (
    InvalidResponse,
    async_fetch_current_measures,
    async_fetch_locations,
)

CONF_LOCATION = "location"
MANUAL = "manual"

MANUAL_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_LOCATION_ID): vol.All(vol.Coerce(int), vol.Range(min=1)),
    }
)


def location_name(data: dict[str, Any], location_id: int) -> str:
    """The name the owner gave the location, as the API reports it."""
    return (
        data.get("publicLocationName")
        or data.get("locationName")
        or f"AirGradient {location_id}"
    )


def _setting(model: Any) -> str:
    """AirGradient model codes start I- for indoor monitors, O- for outdoor."""
    if isinstance(model, str):
        if model.upper().startswith("O-"):
            return "outdoor"
        if model.upper().startswith("I-"):
            return "indoor"
    return ""


def nearest_locations(
    locations: list[dict[str, Any]],
    latitude: float,
    longitude: float,
    exclude: set[str],
    limit: int = PICKER_SIZE,
) -> list[tuple[float, dict[str, Any]]]:
    """The `limit` closest locations (distance in km), skipping configured ones."""
    ranked: list[tuple[float, dict[str, Any]]] = []
    for loc in locations:
        lat, lon = loc.get("latitude"), loc.get("longitude")
        if not isinstance(lat, int | float) or not isinstance(lon, int | float):
            continue
        if str(loc["locationId"]) in exclude:
            continue
        metres = distance(latitude, longitude, lat, lon)
        if metres is not None:
            ranked.append((metres / 1000, loc))
    ranked.sort(key=lambda pair: pair[0])
    return ranked[:limit]


def option_label(km: float, loc: dict[str, Any]) -> str:
    parts = [f"{km:.1f} km" if km < 10 else f"{km:.0f} km"]
    if setting := _setting(loc.get("model")):
        parts.append(setting)
    if loc.get("offline"):
        parts.append("offline")
    return f"{location_name(loc, loc['locationId'])} ({', '.join(parts)})"


class AirGradientPublicConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pick a nearby public location, or enter an ID by hand."""

    VERSION = 1

    def __init__(self) -> None:
        self._locations: dict[int, dict[str, Any]] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            choice = user_input[CONF_LOCATION]
            if choice == MANUAL:
                return await self.async_step_manual()
            location_id = int(choice)
            data, error = await self._async_validate(location_id)
            if error:
                # The list had it a moment ago, so this is the network or the API.
                return self.async_abort(reason=error)
            return self._create(location_id, data)

        try:
            locations = await async_fetch_locations(self.hass)
        except (aiohttp.ClientError, TimeoutError, InvalidResponse):
            # The list is a convenience; typing an ID still works without it.
            return await self.async_step_manual()
        self._locations = {loc["locationId"]: loc for loc in locations}

        configured = {
            entry.unique_id
            for entry in self._async_current_entries(include_ignore=False)
            if entry.unique_id
        }
        nearest = nearest_locations(
            locations,
            self.hass.config.latitude,
            self.hass.config.longitude,
            configured,
        )
        if not nearest:
            return await self.async_step_manual()

        options = [
            SelectOptionDict(value=str(loc["locationId"]), label=option_label(km, loc))
            for km, loc in nearest
        ]
        options.append(
            SelectOptionDict(value=MANUAL, label="Enter a location ID instead")
        )
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION): SelectSelector(
                        SelectSelectorConfig(
                            options=options, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
            description_placeholders={
                "count": str(len(nearest)),
                "total": f"{len(locations):,}",
            },
        )

    async def async_step_manual(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            location_id = user_input[CONF_LOCATION_ID]
            data, error = await self._async_validate(location_id)
            if not error:
                return self._create(location_id, data)
            errors["base"] = error

        return self.async_show_form(
            step_id="manual",
            data_schema=self.add_suggested_values_to_schema(MANUAL_SCHEMA, user_input),
            errors=errors,
            description_placeholders={"map_url": MAP_URL},
        )

    async def _async_validate(
        self, location_id: int
    ) -> tuple[dict[str, Any] | None, str | None]:
        """Claim the unique ID and confirm the location answers: (data, error)."""
        await self.async_set_unique_id(str(location_id))
        self._abort_if_unique_id_configured()
        try:
            return await async_fetch_current_measures(self.hass, location_id), None
        except aiohttp.ClientResponseError as err:
            return None, "not_public" if err.status == 404 else "cannot_connect"
        except (aiohttp.ClientError, TimeoutError, InvalidResponse):
            return None, "cannot_connect"

    def _create(self, location_id: int, data: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(
            title=location_name(data, location_id),
            data={CONF_LOCATION_ID: location_id},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return AirGradientPublicOptionsFlow()


class AirGradientPublicOptionsFlow(OptionsFlow):
    """Options: polling interval."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL_MINUTES, DEFAULT_SCAN_INTERVAL_MINUTES
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL_MINUTES, default=current): vol.All(
                    vol.Coerce(int),
                    vol.Range(
                        min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES
                    ),
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
