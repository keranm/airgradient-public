"""The AirGradient Public Location integration."""

from __future__ import annotations

from pathlib import Path

import homeassistant.helpers.config_validation as cv
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .const import CARD_URL_PATH, CONF_LOCATION_ID, DOMAIN, ISSUE_LOCATION_GONE
from .coordinator import AirGradientPublicCoordinator

PLATFORMS = [Platform.SENSOR]

# This integration has no YAML configuration — it is set up from config entries
# (async_setup only serves the bundled Lovelace card).
CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

AirGradientPublicConfigEntry = ConfigEntry[AirGradientPublicCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Serve the bundled Lovelace card and load it on every dashboard.

    The card must be cached. `add_extra_js_url` makes the frontend load it with a
    bare, un-retried `import()` in index.html: if that one request is slow or
    fails, the element is never defined and Lovelace renders "Custom element
    doesn't exist" — a "Configuration error" box that only a page reload clears.
    Served without cache headers this file was the only card JS on the instance
    needing a live network round-trip on *every* page load, so it lost that race
    intermittently. Cached, it comes off disk like every other card.

    Caching means the URL has to carry the version, or an upgrade would keep
    serving the stale card for the life of the cache entry. Same trick HACS uses
    with `?hacstag=`. The query string does not affect static-path routing.
    """
    card_path = Path(__file__).parent / "www" / "airgradient-map-card.js"
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL_PATH, str(card_path), cache_headers=True)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    add_extra_js_url(hass, f"{CARD_URL_PATH}?v={integration.version}")
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: AirGradientPublicConfigEntry
) -> bool:
    """Set up a public location from a config entry."""
    coordinator = AirGradientPublicCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def _async_options_updated(
    hass: HomeAssistant, entry: AirGradientPublicConfigEntry
) -> None:
    """Reload the entry when options (poll interval) change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(
    hass: HomeAssistant, entry: AirGradientPublicConfigEntry
) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(
    hass: HomeAssistant, entry: AirGradientPublicConfigEntry
) -> None:
    """Drop the location-gone notice with the entry it was about."""
    ir.async_delete_issue(
        hass,
        DOMAIN,
        ISSUE_LOCATION_GONE.format(location_id=entry.data[CONF_LOCATION_ID]),
    )
