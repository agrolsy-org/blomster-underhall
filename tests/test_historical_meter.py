"""Recorder-kontraktet med syntetiska mätarvärden."""

import asyncio
from datetime import UTC, datetime, timedelta
import importlib.util
from pathlib import Path
import sys
import types
from unittest.mock import AsyncMock

import pytest


AT = datetime(2025, 6, 15, 12, 0, tzinfo=UTC)
ENTITY = "sensor.test_meter"
COMPONENT = Path(__file__).parents[1] / "custom_components/blomster_maintenance"


@pytest.fixture
def history(monkeypatch):
    hass = object()
    executor = AsyncMock()
    modules = {
        "homeassistant": {},
        "homeassistant.components": {},
        "homeassistant.components.recorder": {"get_instance": lambda _hass: executor},
        "homeassistant.components.recorder.history": {"get_significant_states": object()},
        "homeassistant.core": {"HomeAssistant": object, "State": object},
        "homeassistant.exceptions": {"HomeAssistantError": RuntimeError, "ServiceValidationError": ValueError},
    }
    for name, exports in modules.items():
        module = types.ModuleType(name)
        vars(module).update(exports)
        monkeypatch.setitem(sys.modules, name, module)

    spec = importlib.util.spec_from_file_location("historical_fixture", COMPONENT / "history.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, hass, executor.async_add_executor_job


def sample(value, timestamp):
    return types.SimpleNamespace(state=value, last_updated=timestamp, attributes={"unit_of_measurement": "L"})


def recorder_window(*samples):
    def read(_job, _hass, start, end, _entity_ids, _filters, include_start, *_options):
        earlier = [row for row in samples if row.last_updated < start]
        rows = [row for row in samples if start < row.last_updated < end]
        if include_start and earlier:
            baseline = types.SimpleNamespace(**vars(earlier[-1]))
            baseline.last_updated = start
            rows.insert(0, baseline)
        return {ENTITY: rows}

    return read


@pytest.mark.parametrize("difference_us", [0, 1, 2000000])
def test_meter_at_includes_exact_time_and_ignores_later_samples(history, difference_us):
    module, hass, read = history
    after = AT + timedelta(microseconds=1)
    read.side_effect = recorder_window(
        sample("12", AT - timedelta(seconds=3)),
        sample("19", AT - timedelta(microseconds=difference_us)),
        sample("31", after),
    )
    assert asyncio.run(module.async_meter_at(hass, ENTITY, AT)) == (19.0, "L")
    read.assert_awaited_once_with(
        module.get_significant_states, hass, after, after, [ENTITY],
        None, True, False, False, False,
    )


@pytest.mark.parametrize("value", ["unknown", "unavailable", "nan", "inf"])
def test_latest_invalid_meter_is_not_replaced_by_earlier_value(history, value):
    module, hass, read = history
    read.side_effect = recorder_window(sample("12", AT - timedelta(seconds=1)), sample(value, AT))
    with pytest.raises(RuntimeError, match="inte numerisk"):
        asyncio.run(module.async_meter_at(hass, ENTITY, AT))


def test_absent_recorder_sample_is_rejected(history):
    module, hass, read = history
    read.side_effect = recorder_window(sample("31", AT + timedelta(microseconds=1)))
    with pytest.raises(RuntimeError, match="Recorder saknar"):
        asyncio.run(module.async_meter_at(hass, ENTITY, AT))


def test_recorder_failure_is_rejected(history):
    module, hass, read = history
    read.side_effect = RuntimeError("Unavailable")
    with pytest.raises(RuntimeError, match="kunde inte hämtas"):
        asyncio.run(module.async_meter_at(hass, ENTITY, AT))


def test_performed_at_requires_an_unambiguous_past_timestamp(history):
    module, _, _ = history
    assert module.parse_performed_at("2025-06-15T14:00:00+02:00") == AT
    assert module.parse_performed_at("2025-06-15T12:00Z") == AT
    for text in (
        "2025-06-15T14:00:00",
        "15 juni 14:00",
        "2025-06-15T14:00:00+01:99",
        "0001-01-01T00:00:00+23:00",
        "2075-06-15T14:00:00Z",
    ):
        with pytest.raises(ValueError):
            module.parse_performed_at(text)
