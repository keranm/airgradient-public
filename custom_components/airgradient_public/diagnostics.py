"""Diagnostics for AirGradient Public Location.

Everything here comes from a public API, so nothing needs redacting.
"""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from . import AirGradientPublicConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: AirGradientPublicConfigEntry
) -> dict[str, Any]:
    coordinator = entry.runtime_data
    return {
        "entry": {"data": dict(entry.data), "options": dict(entry.options)},
        "last_update_success": coordinator.last_update_success,
        "update_interval_s": coordinator.update_interval.total_seconds()
        if coordinator.update_interval
        else None,
        "data": coordinator.data,
    }
