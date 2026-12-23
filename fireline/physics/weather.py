"""Weather with a mid-run wind veer and humidity drop, enabled by default."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Weather:
    """Conditions for one step. Wind direction is where the wind blows from."""

    wind_ms: float
    wind_from_deg: float
    humidity_pct: float


@dataclass(frozen=True)
class ShiftSchedule:
    """Base weather plus one step change. Set ``shift_step=None`` to disable it."""

    base: Weather = Weather(6.0, 270.0, 45.0)
    shift_step: int | None = 18
    veer_deg: float = 90.0
    wind_gain_ms: float = 3.0
    humidity_drop_pct: float = 15.0

    def at(self, step: int) -> Weather:
        """Return the weather that drives the transition out of ``step``."""
        if self.shift_step is None or step < self.shift_step:
            return self.base
        return Weather(
            self.base.wind_ms + self.wind_gain_ms,
            (self.base.wind_from_deg + self.veer_deg) % 360.0,
            max(0.0, self.base.humidity_pct - self.humidity_drop_pct),
        )
