"""Import Brunata meter readings into long-term statistics."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from typing import Any

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    get_last_statistics,
)
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import EnergyConverter, VolumeConverter

from .api import BrunataClient
from .const import (
    DOMAIN,
    ENERGY_UNITS,
    HISTORY_CHUNK,
    HISTORY_MAX_EMPTY_CHUNKS,
    HISTORY_MIN_RANGE,
)
from .models import BrunataMeter

_LOGGER = logging.getLogger(__name__)


def statistic_id(meter: BrunataMeter) -> str:
    """Return the external statistic id of a meter."""
    return f"{DOMAIN}:{meter.key}_{meter.meter_no}"


async def async_import_history(
    hass: HomeAssistant, client: BrunataClient, meters: list[BrunataMeter]
) -> None:
    """Add the complete hours that are not in the statistics yet."""
    for meter in meters:
        if meter.native_unit is not None and meter.reading_date is not None:
            await _import_meter(hass, client, meter)


async def _import_meter(
    hass: HomeAssistant, client: BrunataClient, meter: BrunataMeter
) -> None:
    stat_id = statistic_id(meter)
    end = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    last = await get_instance(hass).async_add_executor_job(
        get_last_statistics, hass, 1, stat_id, True, {"state", "sum"}
    )
    if stat_id in last:
        row = last[stat_id][0]
        start = dt_util.utc_from_timestamp(row["start"]) + timedelta(hours=1)
        if meter.reading_date < start or start >= end:
            return
        readings = await _fetch_range(client, meter.meter_id, start, end)
        total, previous = row["sum"] or 0.0, row["state"]
    else:
        start = datetime.min.replace(tzinfo=dt_util.UTC)
        readings = await _fetch_all(client, meter, end)
        total, previous = 0.0, None

    statistics: list[StatisticData] = []
    for hour, value in _last_value_per_hour(readings, start, end):
        if previous is not None and value >= previous:
            total += value - previous
        elif previous is not None:
            _LOGGER.warning(
                "%s went down from %s to %s at %s", stat_id, previous, value, hour
            )
        previous = value
        statistics.append(StatisticData(start=hour, state=value, sum=total))

    if not statistics:
        return
    _LOGGER.debug(
        "Adding %d hours to %s, from %s to %s",
        len(statistics),
        stat_id,
        statistics[0]["start"],
        statistics[-1]["start"],
    )
    async_add_external_statistics(hass, _metadata(meter, stat_id), statistics)


async def _fetch_all(
    client: BrunataClient, meter: BrunataMeter, end: datetime
) -> list[dict[str, Any]]:
    """Read back in time until the mounting date or a run of empty chunks."""
    readings: list[dict[str, Any]] = []
    empty_chunks = 0
    chunk_end = end
    while empty_chunks < HISTORY_MAX_EMPTY_CHUNKS:
        if meter.mounting_date and chunk_end <= meter.mounting_date:
            break
        chunk = await _fetch_range(
            client, meter.meter_id, chunk_end - HISTORY_CHUNK, chunk_end
        )
        empty_chunks = 0 if chunk else empty_chunks + 1
        readings.extend(chunk)
        chunk_end -= HISTORY_CHUNK
    _LOGGER.debug(
        "Read %d readings of meter %s back to %s",
        len(readings),
        meter.meter_id,
        chunk_end,
    )
    return readings


async def _fetch_range(
    client: BrunataClient, meter_id: int, start: datetime, end: datetime
) -> list[dict[str, Any]]:
    """Read a range, and split it while Brunata leaves readings out."""
    readings, limited = await client.get_meter_values(meter_id, start, end)
    if not limited:
        return readings
    if end - start <= HISTORY_MIN_RANGE:
        _LOGGER.warning(
            "Brunata left readings of meter %s out between %s and %s",
            meter_id,
            start,
            end,
        )
        return readings
    _LOGGER.debug(
        "Splitting %s to %s of meter %s, limited to %d readings",
        start,
        end,
        meter_id,
        len(readings),
    )
    middle = start + (end - start) / 2
    return await _fetch_range(client, meter_id, start, middle) + await _fetch_range(
        client, meter_id, middle, end
    )


def _last_value_per_hour(
    readings: list[dict[str, Any]], start: datetime, end: datetime
) -> list[tuple[datetime, float]]:
    """Return the last reading of each complete hour, oldest first."""
    per_hour: dict[datetime, tuple[datetime, float]] = {}
    for reading in readings:
        if reading.get("value") is None or not reading.get("readingDate"):
            continue
        date = dt_util.as_utc(dt_util.parse_datetime(reading["readingDate"]))
        if not start <= date < end:
            continue
        hour = date.replace(minute=0, second=0, microsecond=0)
        if hour not in per_hour or per_hour[hour][0] < date:
            per_hour[hour] = (date, float(reading["value"]))
    return [(hour, per_hour[hour][1]) for hour in sorted(per_hour)]


def _metadata(meter: BrunataMeter, stat_id: str) -> StatisticMetaData:
    return StatisticMetaData(
        mean_type=StatisticMeanType.NONE,
        has_sum=True,
        name=f"Brunata {meter.key.replace('_', ' ')} {meter.meter_no}",
        source=DOMAIN,
        statistic_id=stat_id,
        unit_class=(
            EnergyConverter.UNIT_CLASS
            if meter.unit in ENERGY_UNITS
            else VolumeConverter.UNIT_CLASS
        ),
        unit_of_measurement=meter.native_unit,
    )
