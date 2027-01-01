"""Läs den registrerade mätarställningen vid utförandet."""

from datetime import UTC, datetime, timedelta
from math import isfinite
import re

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.history import get_significant_states
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError


_TIMESTAMP_WITH_OFFSET = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)"
)


def parse_performed_at(value: str) -> datetime:
    """Acceptera en tidigare, entydig ISO 8601-tid med tidszon."""
    if not _TIMESTAMP_WITH_OFFSET.fullmatch(value):
        raise ServiceValidationError("Utförandetid ska anges i ISO 8601 med tidszon")
    try:
        performed_at = datetime.fromisoformat(value)
        instant = performed_at.astimezone(UTC)
    except (ValueError, OverflowError) as err:
        raise ServiceValidationError("Utförandetid ska anges i ISO 8601 med tidszon") from err
    if instant > datetime.now(UTC):
        raise ServiceValidationError("Utförandetid får inte ligga i framtiden")
    return performed_at


async def async_meter_at(hass: HomeAssistant, entity_id: str, performed_at: datetime) -> tuple[float, str | None]:
    """Läs senaste Recorder-tillstånd vid eller före den angivna tiden."""
    # En tom period ger bara Recorders starttillstånd: den senaste posten
    # strikt före gränsen. Nästa mikrosekund inkluderar själva utförandet.
    try:
        cutoff = performed_at.astimezone(UTC) + timedelta(microseconds=1)
        history = await get_instance(hass).async_add_executor_job(
            get_significant_states,
            hass,
            cutoff,
            cutoff,
            [entity_id],
            None,
            True,
            False,
            False,
            False,
        )
    except Exception as err:
        raise HomeAssistantError("Mätarställningen kunde inte hämtas från Recorder") from err
    states: list[State] = history.get(entity_id, [])
    if not states or states[0].last_updated > cutoff:
        raise HomeAssistantError("Recorder saknar mätarställning vid den angivna tiden")
    state = states[0]
    try:
        value = float(state.state)
    except (TypeError, ValueError) as err:
        raise HomeAssistantError("Mätarställningen i Recorder är inte numerisk") from err
    if not isfinite(value):
        raise HomeAssistantError("Mätarställningen i Recorder är inte numerisk")
    return value, state.attributes.get("unit_of_measurement")
