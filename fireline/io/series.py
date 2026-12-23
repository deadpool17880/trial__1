"""Per-step weather from packets, honouring arrival time."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..physics.weather import Weather


@dataclass(frozen=True)
class SeriesWeather:
    """One ``Weather`` per step; the last one persists."""

    values: tuple[Weather, ...]

    def at(self, step: int) -> Weather:
        """Weather for ``step``."""
        return self.values[min(step, len(self.values) - 1)]


def series_from_packets(
    packets: pd.DataFrame, scenario: str, last_step: int, as_of: int | None = None
) -> SeriesWeather:
    """Median of each measurement step, using only packets arrived by ``as_of``."""
    p = packets[packets.scenario_id == scenario]
    if as_of is not None:
        p = p[p.available_step <= as_of]
    values: list[Weather] = []
    previous = Weather(6.0, 90.0, 45.0)
    for step in range(last_step + 1):
        now = p[p.event_step == step]
        rad = np.radians(now.wind_from_deg.dropna())
        speed, humidity = now.wind_ms.median(), now.humidity_pct.median()
        previous = Weather(
            previous.wind_ms if pd.isna(speed) else float(speed),
            previous.wind_from_deg
            if rad.empty
            else float(np.degrees(np.arctan2(np.sin(rad).mean(), np.cos(rad).mean())) % 360),
            previous.humidity_pct if pd.isna(humidity) else float(humidity),
        )
        values.append(previous)
    return SeriesWeather(tuple(values))
