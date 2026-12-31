"""Ticks that did not save, and the Lock Screen Live Activity.

Run through the blueprint and the real integration, against mocked HTTP: what
matters is the card a shopper gets for each answer Calendora can give.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component

from custom_components.calendora.const import API_BASE_URL, DOMAIN

from .test_shop_blueprint_behaviour import (  # noqa: F401 (fixtures)
    LIST_ITEMS_PAYLOAD,
    TAG,
    TODO_ENTITY,
    _arrive,
    _setup,
    _tap,
    notifications,
    phone_fixture,
    ticked,
)

BASE = f"{API_BASE_URL}/api/v1"
ITEMS = f"{BASE}/lists/lst-1/items"
TRIPS = f"{BASE}/shop-trips"
STARTED = {"tripId": "t1", "started": True, "delivered": 1}


@pytest.fixture(autouse=True)
async def _morning(hass: HomeAssistant, freezer) -> None:
    assert await async_setup_component(hass, "homeassistant", {})
    freezer.move_to("2026-12-30 10:00:00+00:00")


def _calls(mocker, method: str, url: str) -> list:
    return [c for c in mocker.mock_calls if c[0] == method and str(c[1]) == url]


def _answer(mocker, method: str, url: str, **kwargs) -> None:
    """Replace the answer for one address; the first match wins otherwise."""
    mocker._mocks = [
        m
        for m in mocker._mocks
        if not (m.method.lower() == method and str(m._url) == url)
    ]
    getattr(mocker, method)(url, **kwargs)


async def _reach_shop(hass, freezer) -> None:
    """Arrive without assuming a card follows."""
    from homeassistant.util import dt as dt_util
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    hass.states.async_set("person.test", "The shop", {"in_zones": ["zone.the_shop"]})
    await hass.async_block_till_done()
    freezer.move_to(dt_util.utcnow() + timedelta(minutes=3))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()


async def _leave_shop(hass) -> None:
    hass.states.async_set("person.test", "not_home", {"in_zones": []})
    await hass.async_block_till_done()


# ------------------------------------------------------------ unsaved ticks


async def test_a_refused_tick_is_named_and_stays_on_the_card(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    """One saved, one refused: the card says one, and still offers it."""
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)
    _answer(aioclient_mock, "patch", f"{ITEMS}/i2", status=500, json={"error": "x"})

    await _tap(hass, "CALENDORA_SHOP_GOT_BATCH", ["i1", "i2"])

    assert len(notifications) == 1, "an unsaved tick was met with silence"
    card = notifications[0].data
    assert card["title"].endswith("1 not saved")
    assert "didn't save" in card["message"]
    assert "Bread" in card["message"] and "Milk" not in card["message"]


async def test_a_clear_list_is_not_announced_when_the_ticks_failed(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    await _setup(hass, phone, aioclient_mock, completion_card=True)
    await _arrive(hass, freezer, notifications)
    for item in LIST_ITEMS_PAYLOAD["items"]:
        _answer(aioclient_mock, "patch", f"{ITEMS}/{item['id']}", exc=TimeoutError())

    await _tap(hass, "CALENDORA_SHOP_GOT_ALL")

    assert [n.data["title"] for n in notifications] == ["The shop — 5 not saved"]


async def test_an_unreachable_calendora_is_said_out_loud(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    """The list itself is unavailable, which used to end the run in silence."""
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)
    _answer(aioclient_mock, "get", f"{BASE}/lists", exc=TimeoutError())
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(TODO_ENTITY).state == "unavailable"

    await _tap(hass, "CALENDORA_SHOP_GOT_BATCH", ["i1"])

    assert [n.data["title"] for n in notifications] == ["The shop — not saved"]
    data = notifications[0].data["data"]
    assert data["action_data"]["item_ids"] == ["i1"], "a retry must tick the same"
    assert len(data["actions"]) == 4


async def test_a_lost_reply_is_not_called_unsaved(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    """The tick timed out but the list shows it saved. The list wins."""
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)
    _answer(aioclient_mock, "patch", f"{ITEMS}/i1", exc=TimeoutError())
    saved = [
        {**item, "isChecked": item["id"] == "i1"} for item in LIST_ITEMS_PAYLOAD["items"]
    ]
    _answer(aioclient_mock, "get", ITEMS, json={**LIST_ITEMS_PAYLOAD, "items": saved})

    await _tap(hass, "CALENDORA_SHOP_GOT_BATCH", ["i1"])

    assert [n.data["title"] for n in notifications] == ["The shop — 4 things"]


# ------------------------------------------------------------- Live Activity


@pytest.mark.parametrize(
    "answer",
    [
        {"json": {"tripId": None, "started": False, "reason": "off"}},
        {"status": 201, "json": {**STARTED, "delivered": 0}},
        {"status": 403, "json": {"error": "no", "code": "forbidden"}},
        {"status": 500, "json": {}},
        {"exc": TimeoutError()},
    ],
    ids=["off", "no phone", "refused", "server error", "unreachable"],
)
async def test_the_card_is_sent_whatever_calendora_answers(
    hass, notifications, phone, freezer, aioclient_mock, answer  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, **answer)
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)  # asserts the card
    assert len(_calls(aioclient_mock, "POST", TRIPS)) == 1


async def test_a_delivered_live_activity_keeps_the_card_quiet_until_they_leave(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, status=201, json=STARTED)
    aioclient_mock.post(f"{TRIPS}/t1/end", json={"tripId": "t1", "ended": True})
    await _setup(hass, phone, aioclient_mock)
    await _reach_shop(hass, freezer)

    assert notifications == [], "two lists on one phone"
    body = _calls(aioclient_mock, "POST", TRIPS)[0][2]
    assert body["listId"] == "lst-1" and body["shopName"] == "The shop"

    # Losing sight of somebody is not leaving.
    hass.states.async_set("person.test", "unavailable")
    await hass.async_block_till_done()
    assert not _calls(aioclient_mock, "POST", f"{TRIPS}/t1/end")

    await _leave_shop(hass)
    await _leave_shop(hass)
    assert len(_calls(aioclient_mock, "POST", f"{TRIPS}/t1/end")) == 1


async def test_a_trip_survives_a_reload(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, status=201, json=STARTED)
    aioclient_mock.post(f"{TRIPS}/t1/end", json={"tripId": "t1", "ended": True})
    await _setup(hass, phone, aioclient_mock)
    await _reach_shop(hass, freezer)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    await _leave_shop(hass)
    assert len(_calls(aioclient_mock, "POST", f"{TRIPS}/t1/end")) == 1


async def test_stop_on_the_lock_screen_silences_this_shop_today(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, status=201, json=STARTED)
    aioclient_mock.post(f"{TRIPS}/t1/end", status=404, json={"error": "over"})
    aioclient_mock.get(f"{TRIPS}/t1", json={"tripId": "t1", "status": "stopped"})
    await _setup(hass, phone, aioclient_mock)
    await _reach_shop(hass, freezer)
    await _leave_shop(hass)

    freezer.tick(timedelta(hours=3))
    await _reach_shop(hass, freezer)

    assert notifications == []
    assert len(_calls(aioclient_mock, "POST", TRIPS)) == 1, "a stopped trip restarted"


async def test_a_trip_that_is_over_sends_no_replacement(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, status=201, json={**STARTED, "delivered": 0})
    aioclient_mock.get(f"{TRIPS}/t1", json={"tripId": "t1", "status": "ended"})
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)
    await _tap(hass, "CALENDORA_SHOP_GOT_BATCH", ["i1"])
    assert notifications == []


async def test_not_shopping_ends_the_trip_in_calendora(
    hass, notifications, phone, freezer, aioclient_mock  # noqa: F811
) -> None:
    aioclient_mock.post(TRIPS, status=201, json={**STARTED, "delivered": 0})
    aioclient_mock.post(f"{TRIPS}/t1/end", json={"tripId": "t1", "ended": True})
    await _setup(hass, phone, aioclient_mock)
    await _arrive(hass, freezer, notifications)
    # Not `_tap`: this branch then sleeps until midnight, so waiting for it to
    # finish would never return.
    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": "CALENDORA_SHOP_STOP", "tag": TAG}
    )
    # `sleep(0)`: the clock is frozen, so a real sleep would never wake.
    for _ in range(20000):
        await asyncio.sleep(0)
        if _calls(aioclient_mock, "POST", f"{TRIPS}/t1/end"):
            break
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "automation.automation_0"}, blocking=True
    )
    assert len(_calls(aioclient_mock, "POST", f"{TRIPS}/t1/end")) == 1


async def test_another_integrations_list_is_refused(
    hass, notifications, phone, aioclient_mock  # noqa: F811
) -> None:
    await _setup(hass, phone, aioclient_mock)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "tick_items",
            {"list": "todo.somebody_elses", "items": ["i1"]},
            blocking=True,
            return_response=True,
        )
