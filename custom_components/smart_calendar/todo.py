"""A to-do list for everyone of the household: their to-dos and what is planned for them today. Tick off to complete, add new to-dos."""
from __future__ import annotations

from datetime import date

from homeassistant.components.todo import TodoItem, TodoItemStatus, TodoListEntity, TodoListEntityFeature
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .sensor import person


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities) -> None:
    d = hass.data[DOMAIN][entry.entry_id]
    c, api = d["coordinator"], d["api"]
    known: set[int] = set()

    @callback
    def _add() -> None:
        new = []
        for u in (c.data or {}).get("users") or []:
            if u["id"] not in known:
                known.add(u["id"])
                new.append(HouseholdList(c, api, entry, u))
        if new:
            async_add_entities(new)

    _add()
    entry.async_on_unload(c.async_add_listener(_add))


class HouseholdList(CoordinatorEntity, TodoListEntity):
    _attr_has_entity_name = True
    _attr_icon = "mdi:clipboard-list-outline"
    _attr_supported_features = TodoListEntityFeature.CREATE_TODO_ITEM | TodoListEntityFeature.UPDATE_TODO_ITEM | TodoListEntityFeature.SET_DUE_DATE_ON_ITEM

    def __init__(self, coordinator, api, entry, user):
        super().__init__(coordinator)
        self._api, self._uid = api, user["id"]
        self._attr_unique_id = f"{entry.entry_id}_{self._uid}_list"
        self._attr_name = f"To-do {user.get('name', '')}".strip()

    @property
    def _p(self) -> dict:
        return person(self.coordinator.data, self._uid)

    @property
    def available(self) -> bool:
        return super().available and bool(self._p)

    def _items(self) -> dict[str, dict]:
        out = {}
        for x in self._p.get("todos") or []:
            out[f"t{x['taskId']}"] = x
        for x in self._p.get("today") or []:
            out.setdefault(f"t{x['taskId']}@{x.get('period') or 0}", x)
        return out

    @property
    def todo_items(self) -> list[TodoItem]:
        items = []
        for uid, x in self._items().items():
            due = None
            if x.get("start"):
                due = dt_util.as_local(dt_util.utc_from_timestamp(x["start"] / 1000))
            elif x.get("due"):
                due = date.fromisoformat(x["due"])
            pts = x.get("points")
            items.append(TodoItem(uid=uid, summary=x["title"], status=TodoItemStatus.NEEDS_ACTION, due=due,
                                  description=f"{pts['done']}/{pts['all']}" if pts else (x.get("location") or None)))
        return items

    async def async_create_todo_item(self, item: TodoItem) -> None:
        due = item.due.isoformat()[:10] if item.due else None
        await self._api.add_todo(item.summary or "", self._uid, due)
        await self.coordinator.async_request_refresh()

    async def async_update_todo_item(self, item: TodoItem) -> None:
        x = self._items().get(item.uid or "")
        if x and item.status == TodoItemStatus.COMPLETED:
            await self._api.done(x["taskId"], x.get("period") or 0)
            await self.coordinator.async_request_refresh()
