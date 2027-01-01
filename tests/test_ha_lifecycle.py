from datetime import date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import pytest
pytest.importorskip("homeassistant")
pytest.importorskip("pytest_homeassistant_custom_component")

from homeassistant.auth.const import GROUP_ID_READ_ONLY
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.blomster_maintenance import async_setup_entry, async_unload_entry
from custom_components.blomster_maintenance.const import (
    CONF_BLADE_INTERVAL_HOURS,
    CONF_BLADE_USAGE_ENTITY,
    CONF_BLADE_WARNING_ENTITY,
    CONF_WATER_INSTALLATION_DATE,
    CONF_WATER_SOURCE_ENTITY,
    DOMAIN,
    SERVICE_ACKNOWLEDGE_MAINTENANCE,
    SERVICE_CONFIGURE_ITEM,
    SERVICE_DELETE_MAINTENANCE,
    SERVICE_IMPORT_WATER_HISTORY,
    SERVICE_RECORD_MAINTENANCE,
    SERVICE_SET_WATER_BASELINE,
)
from custom_components.blomster_maintenance.sensor import ServiceBookSensor, _item_status
from custom_components.blomster_maintenance.storage import MaintenanceEvent, MaintenanceItem


ENTRY_DATA = {
    CONF_WATER_SOURCE_ENTITY: "sensor.water",
    CONF_WATER_INSTALLATION_DATE: date(2026, 1, 1),
    CONF_BLADE_USAGE_ENTITY: "sensor.blade_hours",
    CONF_BLADE_WARNING_ENTITY: "sensor.blade_limit",
    CONF_BLADE_INTERVAL_HOURS: 150,
}

SERVICE_PAYLOADS = {
    SERVICE_SET_WATER_BASELINE: {"baseline_liters": 0},
    SERVICE_CONFIGURE_ITEM: {"item_id": "test_item", "name": "Test"},
    SERVICE_RECORD_MAINTENANCE: {"item_id": "test_item", "name": "Test"},
    SERVICE_DELETE_MAINTENANCE: {"item_id": "test_item", "event_id": "test_event"},
    SERVICE_ACKNOWLEDGE_MAINTENANCE: {"item_id": "test_item"},
}
SERVICES = {
    SERVICE_SET_WATER_BASELINE,
    SERVICE_CONFIGURE_ITEM,
    SERVICE_RECORD_MAINTENANCE,
    SERVICE_DELETE_MAINTENANCE,
    SERVICE_IMPORT_WATER_HISTORY,
    SERVICE_ACKNOWLEDGE_MAINTENANCE,
}


async def test_service_book_sorts_by_instant_and_counts_cost_in_ha_year(hass):
    stockholm = ZoneInfo("Europe/Stockholm")
    earlier = MaintenanceItem("earlier", "Earlier", events=[
        MaintenanceEvent("before", "2026-01-01T00:15:00+02:00", cost=125),
    ])
    later = MaintenanceItem("later", "Later", events=[
        MaintenanceEvent("after", "2025-12-31T23:30:00+00:00", cost=240),
    ])
    store = SimpleNamespace(items={"earlier": earlier, "later": later})

    with (
        patch.object(dt_util, "DEFAULT_TIME_ZONE", stockholm),
        patch.object(dt_util, "now", return_value=datetime(2026, 1, 1, 1, tzinfo=stockholm)),
    ):
        attributes = ServiceBookSensor(hass, store).extra_state_attributes

    assert [row["item_id"] for row in attributes["latest"]] == ["later", "earlier"]
    assert attributes["total_cost_year"] == 240
    assert attributes["year"] == 2026


@pytest.mark.parametrize("recorded", ["2025-03-01T00:30:00+01:00", "2025-02-28T23:30:00+00:00"])
async def test_monthly_service_due_uses_ha_calendar(hass, recorded):
    item = MaintenanceItem("filter", "Filter", interval_type="months", interval_value=1, events=[
        MaintenanceEvent("recorded", recorded),
    ])

    with patch.object(dt_util, "DEFAULT_TIME_ZONE", ZoneInfo("Europe/Stockholm")):
        assert _item_status(hass, item)["next_due"] == "2025-04-01T00:30:00+02:00"


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_setup_preserves_metadata_registers_services_and_unloads(hass):
    # Home Assistants lätta test-fixture startar inte HTTP-komponenten. Ge
    # integrationen samma minimala gränsyta som den får från HA i drift.
    hass.http = SimpleNamespace(async_register_static_paths=AsyncMock())
    entry = MockConfigEntry(domain=DOMAIN, data=ENTRY_DATA, options={})
    entry.add_to_hass(hass)
    saved_item = MaintenanceItem(
        item_id="luba_blades",
        name="Mina knivar",
        location="Garage",
        warning_entities=["binary_sensor.external_warning"],
    )

    async def load_with_saved_item(store):
        store.items = {"luba_blades": saved_item}

    with (
        patch("custom_components.blomster_maintenance.MaintenanceStore.async_load", load_with_saved_item),
        patch("custom_components.blomster_maintenance.MaintenanceStore.async_save", new=AsyncMock()),
        patch("custom_components.blomster_maintenance.async_import_water_history", new=AsyncMock(return_value=True)),
        patch("custom_components.blomster_maintenance.async_start_water_tracking", new=AsyncMock(return_value=lambda: None)),
        patch("custom_components.blomster_maintenance.async_setup_frontend", new=AsyncMock()),
        patch.object(hass.config_entries, "async_forward_entry_setups", new=AsyncMock()),
        patch.object(hass.config_entries, "async_unload_platforms", new=AsyncMock(return_value=True)),
    ):
        assert await async_setup_entry(hass, entry)
        store = hass.data[DOMAIN][entry.entry_id]
        assert store.items["luba_blades"].name == "Mina knivar"
        assert store.items["luba_blades"].location == "Garage"
        assert store.items["luba_blades"].warning_entities == ["binary_sensor.external_warning"]
        assert SERVICES == {name for name in SERVICES if hass.services.has_service(DOMAIN, name)}

        # Home Assistant gör det första kontot till ägare oavsett grupp. Skapa
        # därför ägaren först och testa därefter ett verkligt read-only-konto.
        owner = await hass.auth.async_create_user("owner")
        non_admin = await hass.auth.async_create_user("non-admin", group_ids=[GROUP_ID_READ_ONLY])
        assert not non_admin.is_admin
        for service, payload in SERVICE_PAYLOADS.items():
            with pytest.raises((Unauthorized, ServiceValidationError)):
                await hass.services.async_call(
                    DOMAIN,
                    service,
                    payload,
                    blocking=True,
                    context=Context(user_id=non_admin.id),
                )

        payload = {"item_id": "water_filter", "name": "Filter"}
        hass.states.async_set("sensor.ackumulerad_vattenforbrukning", "26", {"unit_of_measurement": "L"})
        history_payload = {**payload, "performed_at": "2025-03-30T03:10:00+02:00"}
        with pytest.raises((Unauthorized, ServiceValidationError)):
            await hass.services.async_call(DOMAIN, SERVICE_RECORD_MAINTENANCE, history_payload, blocking=True)
        with pytest.raises((Unauthorized, ServiceValidationError)):
            await hass.services.async_call(
                DOMAIN, SERVICE_RECORD_MAINTENANCE, history_payload,
                blocking=True, context=Context(user_id=non_admin.id),
            )
        await hass.services.async_call(DOMAIN, SERVICE_RECORD_MAINTENANCE, payload, blocking=True)
        with patch("custom_components.blomster_maintenance.async_meter_at", new=AsyncMock(return_value=(18.0, "L"))) as meter_at:
            await hass.services.async_call(
                DOMAIN, SERVICE_RECORD_MAINTENANCE, history_payload,
                blocking=True, context=Context(user_id=owner.id),
            )
        meter_at.assert_awaited_once_with(
            hass, "sensor.ackumulerad_vattenforbrukning",
            datetime.fromisoformat(history_payload["performed_at"]),
        )
        historical, latest = store.items["water_filter"].events
        assert historical.meter_value == 18.0 and historical.performed_at == history_payload["performed_at"]
        assert latest.meter_value == 26.0

        assert await async_unload_entry(hass, entry)
        assert DOMAIN not in hass.data or entry.entry_id not in hass.data[DOMAIN]
        assert not any(hass.services.has_service(DOMAIN, name) for name in SERVICES)


@pytest.mark.usefixtures("enable_custom_integrations")
async def test_options_listener_reloads_entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, data=ENTRY_DATA, options={})
    entry.add_to_hass(hass)
    with patch.object(hass.config_entries, "async_reload", new=AsyncMock(return_value=True)) as reload_entry:
        from custom_components.blomster_maintenance import _async_reload_entry

        await _async_reload_entry(hass, entry)
    reload_entry.assert_awaited_once_with(entry.entry_id)
