"""Sensors for everyone of the household: next task, open today, to-dos, waiting follow-ups. People who join later get theirs on the next update."""
from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN


def person(data: dict | None, uid: int) -> dict:
    return next((u for u in (data or {}).get("users") or [] if u.get("id") == uid), {})


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    c = hass.data[DOMAIN][entry.entry_id]["coordinator"]
    known: set[int] = set()

    @callback
    def _add() -> None:
        data = c.data or {}
        new = []
        for u in data.get("users") or []:
            if u["id"] in known:
                continue
            known.add(u["id"])
            mine = u["id"] == data.get("me")
            new += [cls(c, entry, u, mine) for cls in (NextTask, OpenToday, Todos, Waiting)]
        if new:
            async_add_entities(new)

    _add()
    entry.async_on_unload(c.async_add_listener(_add))


class _Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, user, mine, key, name, icon):
        super().__init__(coordinator)
        self._uid = user["id"]
        # the token's own user keeps the ids of earlier versions, so existing automations keep working
        self._attr_unique_id = f"{entry.entry_id}_{key}" if mine else f"{entry.entry_id}_{self._uid}_{key}"
        self._attr_name = f"{name} {user.get('name', '')}".strip()
        self._attr_icon = icon

    @property
    def _p(self) -> dict:
        return person(self.coordinator.data, self._uid)

    @property
    def available(self) -> bool:
        return super().available and bool(self._p)


class NextTask(_Base):
    def __init__(self, c, e, u, m):
        super().__init__(c, e, u, m, "next", "Next task", "mdi:checkbox-marked-circle-outline")

    @property
    def native_value(self):
        t = self._p.get("today") or []
        return t[0]["title"] if t else "None"

    @property
    def extra_state_attributes(self):
        t = self._p.get("today") or []
        first = t[0] if t else {}
        ts = first.get("start")
        return {
            "start": dt_util.utc_from_timestamp(ts / 1000).isoformat() if ts else None,
            "location": first.get("location"), "task_id": first.get("taskId"),
            "today": [{"title": x["title"], "location": x.get("location"), "start": x.get("start"), "task_id": x.get("taskId")} for x in t],
        }


class OpenToday(_Base):
    _attr_native_unit_of_measurement = "tasks"

    def __init__(self, c, e, u, m):
        super().__init__(c, e, u, m, "open", "Open tasks", "mdi:format-list-checks")

    @property
    def native_value(self):
        return len(self._p.get("today") or [])


class Todos(_Base):
    _attr_native_unit_of_measurement = "tasks"

    def __init__(self, c, e, u, m):
        super().__init__(c, e, u, m, "todos", "To-dos", "mdi:clipboard-check-outline")

    @property
    def native_value(self):
        return len(self._p.get("todos") or [])

    @property
    def extra_state_attributes(self):
        return {"todos": [{"title": x["title"], "due": x.get("due"), "task_id": x.get("taskId")} for x in self._p.get("todos") or []]}


class Waiting(_Base):
    _attr_native_unit_of_measurement = "tasks"

    def __init__(self, c, e, u, m):
        super().__init__(c, e, u, m, "waiting", "Waiting", "mdi:timer-sand")

    @property
    def native_value(self):
        return len(self._p.get("waiting") or [])

    @property
    def extra_state_attributes(self):
        return {"tasks": [{"title": x["title"], "event": x.get("wait_event")} for x in self._p.get("waiting") or []]}
