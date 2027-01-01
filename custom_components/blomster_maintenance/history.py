"""Läs den registrerade mätarställningen vid utförandet."""

from datetime import UTC, datetime, timedelta
from math import isfinite

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.util.dt import parse_datetime


def parse_performed_at(value: str) -> datetime:
    """Acceptera en tidigare, entydig ISO 8601-tid med tidszon."""
    try:
        performed_at = parse_datetime(value)
    except ValueError:
        performed_at = None
    if performed_at is None or performed_at.utcoffset() is None:
        raise ServiceValidationError("Utförandetid ska anges i ISO 8601 med tidszon")
    if performed_at > datetime.now(UTC):
        raise ServiceValidationError("Utförandetid får inte ligga i framtiden")
    return performed_at


async def async_meter_at(hass: HomeAssistant, entity_id: str, performed_at: datetime) -> tuple[float, str | None]:
    """Läs senaste Recorder-tillstånd vid eller före den angivna tiden."""
    instant = performed_at.astimezone(UTC)
    # Recorder hämtar mellan öppna gränser. En liten marginal inkluderar
    # även tillstånd exakt vid utförandet, utan att välja senare mätningar.
    padding = timedelta(microseconds=1)
    try:
        history = await get_instance(hass).async_add_executor_job(
            get_significant_states,
            hass,
            instant - padding,
            instant + padding,
            [entity_id],
            None,
            True,
            False,
            False,
            False,
        )
    except Exception as err:
        raise HomeAssistantError("Mätarställningen kunde inte hämtas från Recorder") from err
    state: State | None = next(
        (sample for sample in reversed(history.get(entity_id, [])) if sample.last_updated <= instant),
        None,
    )
    if state is None:
        raise HomeAssistantError("Recorder saknar mätarställning vid den angivna tiden")
    try:
        value = float(state.state)
    except (TypeError, ValueError) as err:
        raise HomeAssistantError("Mätarställningen i Recorder är inte numerisk") from err
    if not isfinite(value):
        raise HomeAssistantError("Mätarställningen i Recorder är inte numerisk")
    return value, state.attributes.get("unit_of_measurement")
