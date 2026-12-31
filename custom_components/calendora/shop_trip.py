"""What the shopping blueprint needs from Calendora during a trip.

Two things a blueprint cannot do for itself:

- **Know whether a tick was saved.** `todo.update_item` raises when Calendora
  refuses, which ends the automation, and the shopper gets silence from a card
  their tap just dismissed. `tick_items` never raises for that: it answers with
  what was saved and what was not, so the card can say so.
- **Follow the Lock Screen Live Activity** (`/shop-trips`). The trip's id has to
  outlive one automation run, and leaving the shop has to end it.

**Everything about the Live Activity is optional.** Whatever Calendora answers,
or if it does not answer at all, the notification goes out as it always did. The
one exception is the point of the feature: once the Live Activity is really on
the phone, the notification stays quiet, because two lists at once is worse than
either. "Really" means Calendora says it was delivered to at least one phone.

**What cannot be known here:** a tap made while the phone has no signal. Home
Assistant never hears of it, so nothing here can report it, and nothing on the
card may claim otherwise.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .api import CalendoraConflictError, CalendoraError, CalendoraNotFoundError
from .const import DOMAIN, LOGGER

if TYPE_CHECKING:
    from . import CalendoraConfigEntry
    from .coordinator import CalendoraDataUpdateCoordinator

SERVICE_TICK_ITEMS = "tick_items"
SERVICE_TRIP_START = "shop_trip_start"
SERVICE_TRIP_STATUS = "shop_trip_status"
SERVICE_TRIP_END = "shop_trip_end"

STORAGE_VERSION = 1

# A shopper is standing in an aisle. The client's own 30 seconds is right for a
# background refresh and far too long for somebody waiting on a card.
CALL_TIMEOUT = 10

_LIST = {vol.Required("list"): cv.entity_id}
_TRIP = {**_LIST, vol.Required("trip"): cv.string}

TICK_SCHEMA = vol.Schema({**_LIST, vol.Required("items"): [cv.string]})
TRIP_SCHEMA = vol.Schema(_TRIP)
START_SCHEMA = vol.Schema(
    {
        **_TRIP,
        vol.Required("person"): cv.entity_id,
        vol.Required("zone"): cv.entity_id,
        vol.Required("shop"): cv.string,
        vol.Optional("member_id"): vol.Any(None, cv.string),
    }
)


def _storage_key(entry_id: str) -> str:
    return f"{DOMAIN}.shop_trips.{entry_id}"


async def async_tick_items(
    coordinator: CalendoraDataUpdateCoordinator, list_id: str, items: list[str]
) -> dict[str, Any]:
    """Tick items off, and say which ones Calendora did not save."""
    failed: list[str] = []
    for index, item_id in enumerate(items):
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                await _async_tick(coordinator, list_id, item_id)
        except CalendoraNotFoundError as err:
            # About this item only, so the rest still get their turn.
            LOGGER.debug("Calendora does not have a ticked item: %s", err)
            failed.append(item_id)
        except (CalendoraError, TimeoutError) as err:
            # Unreachable, or a key it refuses: the next item would fail the
            # same way after the same wait, so stop here.
            LOGGER.warning(
                "Calendora did not save a tick from the shopping card (%s)",
                type(err).__name__,
            )
            failed.extend(items[index:])
            break

    # Awaited, for the reason `todo.py` gives: a debounced refresh leaves the
    # list stale for the shopper's next tap. It also starts reauth when the key
    # was the problem.
    await coordinator.async_refresh()

    if failed and coordinator.last_update_success:
        # The list as it now stands beats the error. A reply that was lost had
        # still saved the tick, and an item somebody deleted is off the list.
        rows = coordinator.data.lists.get(list_id, {}).get("items") or []
        still_open = {row.get("id") for row in rows if not row.get("isChecked")}
        failed = [item_id for item_id in failed if item_id in still_open]

    return {"saved": [i for i in items if i not in failed], "failed": failed}


async def _async_tick(
    coordinator: CalendoraDataUpdateCoordinator, list_id: str, item_id: str
) -> None:
    """Send one tick, once more on a conflict (§2: nothing was applied)."""
    changes = {"isChecked": True}
    try:
        await coordinator.client.async_update_list_item(list_id, item_id, changes)
    except CalendoraConflictError:
        await coordinator.client.async_update_list_item(list_id, item_id, changes)


class ShopTrips:
    """The Live Activity side of a household's shopping trips."""

    def __init__(self, hass: HomeAssistant, entry: CalendoraConfigEntry) -> None:
        self._hass = hass
        self._entry = entry
        self._client = entry.runtime_data.client
        self._store: Store[dict[str, dict[str, Any]]] = Store(
            hass, STORAGE_VERSION, _storage_key(entry.entry_id)
        )
        # Keyed by the blueprint's trip tag: one per person.
        self._trips: dict[str, dict[str, Any]] = {}
        self._unsub: Any = None

    async def async_setup(self) -> None:
        """Pick up trips that were running before a restart."""
        self._trips = dict(await self._store.async_load() or {})
        self._watch()
        self._entry.async_on_unload(self._stop_watching)

    async def async_start(self, list_id: str, call: dict[str, Any]) -> dict[str, Any]:
        """Tell Calendora somebody arrived. `quiet` means: send no card."""
        trip = call["trip"]
        today = dt_util.now().date().isoformat()
        previous = self._trips.get(trip)

        # STOP on the Live Activity means the same as STOP on the card: silent
        # at that shop until midnight. The phone tells Calendora and not us.
        if (
            previous
            and previous["zone"] == call["zone"]
            and previous["day"] == today
            and await self._async_status(previous) == "stopped"
        ):
            return {"quiet": True, "live": False}

        body = {"listId": list_id, "shopName": call["shop"]}
        if call.get("member_id"):
            body["membershipId"] = call["member_id"]
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                answer = await self._client.async_start_shop_trip(body)
        except (CalendoraError, TimeoutError) as err:
            LOGGER.debug("No Live Activity for this trip (%s)", type(err).__name__)
            return {"quiet": False, "live": False}

        trip_id = answer.get("tripId") if isinstance(answer, dict) else None
        if not trip_id:
            # `off` and friends: the ordinary answer while the feature is off.
            return {"quiet": False, "live": False}

        # `started` alone is not enough: with no phone registered Calendora
        # starts a trip and delivers it to nobody. `already-shopping` hands back
        # the running trip, which is on the phone if it was when we started it.
        live = bool(answer.get("started") and answer.get("delivered")) or bool(
            previous and previous["trip_id"] == trip_id and previous["live"]
        )
        self._trips[trip] = {
            "trip_id": trip_id,
            "person": call["person"],
            "zone": call["zone"],
            "day": today,
            "live": live,
            "open": True,
        }
        await self._async_changed()
        return {"quiet": live, "live": live}

    async def async_status(self, trip: str) -> dict[str, Any]:
        """Say whether the trip is over, which means no further card."""
        record = self._trips.get(trip)
        if record is None or not record["open"]:
            return {"over": False}
        return {"over": await self._async_status(record) not in (None, "active")}

    async def async_end(self, trip: str) -> None:
        """End a trip that is running. Already over is not an error."""
        record = self._trips.get(trip)
        if record is None or not record["open"]:
            return
        # Closed first, so a second location update cannot end it twice. If the
        # request is lost, Calendora ends an idle trip itself after 90 minutes.
        record["open"] = False
        await self._async_changed()
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                await self._client.async_end_shop_trip(record["trip_id"])
        except (CalendoraError, TimeoutError) as err:
            LOGGER.debug("Shop trip was not ended (%s)", type(err).__name__)

    async def _async_status(self, record: dict[str, Any]) -> str | None:
        """Ask Calendora, or None when it cannot say."""
        try:
            async with asyncio.timeout(CALL_TIMEOUT):
                answer = await self._client.async_get_shop_trip(record["trip_id"])
        except (CalendoraError, TimeoutError):
            return None
        return answer.get("status") if isinstance(answer, dict) else None

    async def _async_changed(self) -> None:
        self._watch()
        await self._store.async_save(self._trips)

    @callback
    def _stop_watching(self) -> None:
        if self._unsub is not None:
            self._unsub()
            self._unsub = None

    @callback
    def _watch(self) -> None:
        """Follow the people on a trip, and nobody else.

        Here rather than as a `zone.left` trigger in the blueprint, because a
        trigger is a run, a run stamps `last_triggered`, and the revisit window
        would then silence the next shop after merely driving past this one.
        """
        self._stop_watching()
        people = {trip["person"] for trip in self._trips.values() if trip["open"]}
        if people:
            self._unsub = async_track_state_change_event(
                self._hass, list(people), self._person_moved
            )

    @callback
    def _person_moved(self, event: Event[EventStateChangedData]) -> None:
        state = event.data["new_state"]
        # Not knowing where somebody is does not mean they left.
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return
        zones = state.attributes.get("in_zones")
        if zones is None:
            return
        for tag, trip in self._trips.items():
            if (
                trip["open"]
                and trip["person"] == state.entity_id
                and trip["zone"] not in zones
            ):
                self._entry.async_create_task(self._hass, self.async_end(tag))


async def async_remove_stored_trips(hass: HomeAssistant, entry_id: str) -> None:
    """Forget the trips of a household that was removed."""
    await Store(hass, STORAGE_VERSION, _storage_key(entry_id)).async_remove()


def _resolve(hass: HomeAssistant, entity_id: str) -> tuple[CalendoraConfigEntry, str]:
    """The household and Calendora list id behind a to-do entity.

    From the registry, not the state: an unavailable entity has no attributes,
    and Calendora being unreachable is exactly when this must still work.
    """
    registered = er.async_get(hass).async_get(entity_id)
    if registered is not None and registered.platform == DOMAIN:
        entry = hass.config_entries.async_get_entry(registered.config_entry_id or "")
        coordinator = getattr(entry, "runtime_data", None)
        if entry is not None and coordinator is not None:
            prefix = f"{coordinator.data.household_id}-list-"
            if registered.unique_id.startswith(prefix):
                return entry, registered.unique_id.removeprefix(prefix)
    raise ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key="not_a_calendora_list",
        translation_placeholders={"entity_id": entity_id},
    )


@callback
def async_register_shop_trip_services(hass: HomeAssistant) -> None:
    """Register the blueprint's services, once per Home Assistant."""
    if hass.services.has_service(DOMAIN, SERVICE_TICK_ITEMS):
        return

    async def _tick(call: ServiceCall) -> ServiceResponse:
        entry, list_id = _resolve(hass, call.data["list"])
        return await async_tick_items(entry.runtime_data, list_id, call.data["items"])

    async def _start(call: ServiceCall) -> ServiceResponse:
        entry, list_id = _resolve(hass, call.data["list"])
        return await entry.runtime_data.shop_trips.async_start(list_id, call.data)

    async def _status(call: ServiceCall) -> ServiceResponse:
        entry, _ = _resolve(hass, call.data["list"])
        return await entry.runtime_data.shop_trips.async_status(call.data["trip"])

    async def _end(call: ServiceCall) -> None:
        entry, _ = _resolve(hass, call.data["list"])
        await entry.runtime_data.shop_trips.async_end(call.data["trip"])

    only = SupportsResponse.ONLY
    hass.services.async_register(
        DOMAIN, SERVICE_TICK_ITEMS, _tick, TICK_SCHEMA, supports_response=only
    )
    hass.services.async_register(
        DOMAIN, SERVICE_TRIP_START, _start, START_SCHEMA, supports_response=only
    )
    hass.services.async_register(
        DOMAIN, SERVICE_TRIP_STATUS, _status, TRIP_SCHEMA, supports_response=only
    )
    hass.services.async_register(DOMAIN, SERVICE_TRIP_END, _end, TRIP_SCHEMA)
