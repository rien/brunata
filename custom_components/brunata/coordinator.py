"""Data update coordinator for Brunata."""

from __future__ import annotations

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import BrunataAuthError, BrunataClient, BrunataError
from .const import DOMAIN, UPDATE_INTERVAL
from .models import BrunataMeter, parse_meters
from .statistics import async_import_history

_LOGGER = logging.getLogger(__name__)

type BrunataConfigEntry = ConfigEntry[BrunataCoordinator]


class BrunataCoordinator(DataUpdateCoordinator[dict[int, BrunataMeter]]):
    """Poll the Brunata meters."""

    config_entry: BrunataConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: BrunataConfigEntry, client: BrunataClient
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
        )
        self.client = client
        self._history_task: asyncio.Task[None] | None = None

    async def _async_update_data(self) -> dict[int, BrunataMeter]:
        try:
            meters = await self.client.get_meters(dt_util.now().date())
            overview = await self.client.get_meter_overview()
        except BrunataAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except BrunataError as err:
            raise UpdateFailed(str(err)) from err
        data = parse_meters(meters, overview)
        if self._history_task is None or self._history_task.done():
            self._history_task = self.config_entry.async_create_background_task(
                self.hass, self._async_import_history(data), "brunata_history_import"
            )
        return data

    async def _async_import_history(self, data: dict[int, BrunataMeter]) -> None:
        try:
            await async_import_history(self.hass, self.client, list(data.values()))
        except BrunataError as err:
            _LOGGER.warning("History import failed: %s", err)
