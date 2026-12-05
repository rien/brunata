"""Brunata meter data."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.util import dt as dt_util

from .const import ENERGY_UNITS, METER_KEYS, VOLUME_UNITS


@dataclass(frozen=True)
class BrunataMeter:
    """One allocation of a Brunata meter with its latest reading."""

    meter_id: int
    meter_no: str
    meter_type: int
    allocation_unit: str
    unit: int
    decimals: int
    value: float | None
    reading_date: datetime | None
    mounting_date: datetime | None
    consumption_30_days: float | None

    @property
    def key(self) -> str:
        """Return a stable name for the kind of meter."""
        return METER_KEYS.get(self.allocation_unit, self.allocation_unit.lower())

    @property
    def native_unit(self) -> str | None:
        """Return the Home Assistant unit, or None if it is not supported."""
        return ENERGY_UNITS.get(self.unit) or VOLUME_UNITS.get(self.unit)


def parse_meters(
    meters: list[dict[str, Any]], overview: list[dict[str, Any]]
) -> dict[int, BrunataMeter]:
    """Combine the meter list and the meter overview.

    Meters without a super allocation unit are pulse collectors or undefined
    channels without readings.
    """
    last_30_days = {
        item["meterId"]: item.get("consumptionLast30Days") for item in overview
    }
    result: dict[int, BrunataMeter] = {}
    for item in meters:
        meter = item["meter"]
        if meter.get("superAllocationUnit") is None or meter.get("dismountedDate"):
            continue
        reading = item.get("reading") or {}
        reading_date = reading.get("readingDate")
        mounting_date = meter.get("mountingDate")
        result[meter["meterId"]] = BrunataMeter(
            meter_id=meter["meterId"],
            meter_no=meter["meterNo"],
            meter_type=meter["meterType"],
            allocation_unit=meter["allocationUnit"],
            unit=int(meter["unit"]),
            decimals=meter.get("decimals") or 0,
            value=reading.get("value"),
            reading_date=dt_util.parse_datetime(reading_date) if reading_date else None,
            mounting_date=dt_util.parse_datetime(mounting_date)
            if mounting_date
            else None,
            consumption_30_days=last_30_days.get(meter["meterId"]),
        )
    return result
