"""Shared fixtures for the AirGradient Public Location tests."""

from __future__ import annotations

from unittest.mock import patch

import pytest

LOCATION_ID = 66612

MEASURES = {
    "locationId": LOCATION_ID,
    "locationName": "TinkAir",
    "publicLocationName": "TinkAir",
    "latitude": -35.09,
    "longitude": 138.88,
    "offline": False,
    "pm01": 0.0,
    "pm02": 3.0,
    "pm10": 3.0,
    "pm003Count": 360,
    "atmp": 16.9,
    "rhum": 53,
    "rco2": 405,
    "wifi": -63,
    "tvocIndex": 153,
    "noxIndex": 1,
    "model": "O-1PS",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/ in every test."""
    yield


@pytest.fixture(autouse=True)
def skip_frontend(hass):
    """The test env has no built frontend; the card-serving async_setup is not under test."""
    hass.config.components.update({"http", "frontend"})
    with patch("custom_components.airgradient_public.async_setup", return_value=True):
        yield
