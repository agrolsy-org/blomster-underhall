"""Behörighetskontroller för integrationens skrivande tjänster."""

from __future__ import annotations

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import Unauthorized, UnknownUser


async def async_require_admin(hass: HomeAssistant, call: ServiceCall, *, require_user: bool = False) -> None:
    """Kräv admin för användarinitierade anrop och vid behov även användarkontext."""
    user_id = call.context.user_id
    if not user_id:
        if require_user:
            raise Unauthorized(context=call.context)
        return

    user = await hass.auth.async_get_user(user_id)
    if user is None:
        raise UnknownUser(context=call.context, user_id=user_id)
    if not user.is_admin:
        raise Unauthorized(context=call.context, user_id=user_id)
