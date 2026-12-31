# Calendora for Home Assistant

A Home Assistant integration for [Calendora](https://calendora.app) — the family
calendar, lists and assistant.

> **Status: early.** Your household calendar and your lists, live in Home
> Assistant — and you can tick things off and add to lists from here. Calendar
> events are still read-only; see [Known limits](#known-limits) for why. What has
> shipped so far is in `CHANGELOG.md`.

## Install

This is **not** in the HACS default store. Add it as a custom repository:

1. HACS → ⋮ → **Custom repositories**
2. Repository: `https://github.com/momoz/calendora-hass`
3. Category: **Integration**
4. Download, then **restart Home Assistant**
5. Settings → Devices & Services → **Add Integration** → Calendora

You will be asked for an **API key**. Create one in Calendora's settings. It
needs permission to **read** your household and calendar, and to **read and
write** your lists — the write permission is what lets you tick things off from
Home Assistant. Without it everything still appears; only editing fails.

> The key is a password. Don't paste it into a bug report, a screenshot, or a
> support chat. If it ever gets out, revoke it in Calendora and use
> **Reconfigure** here to enter a new one.

## What you get

**A calendar for the household, and one for each person in it.**

| Entity | What it shows |
|---|---|
| `calendar.<household>` | everything the household has on |
| `calendar.<household>_<name>` | one person's events, **plus everything shared** |
| `sensor.<household>_<name>_next_event` | when that person's next event starts |
| `sensor.<household>_<name>_leave_by` | when they have to set off for their next event with a drive time |
| `sensor.<household>_chores_due` | how many chores are due today or overdue, and which |
| `sensor.<household>_tonights_dinner` | tonight's dinner, worded as Calendora's Today screen words it |
| `todo.<household>_<list>` | one of your Calendora lists, editable |
| `binary_sensor.<household>_<name>_has_a_clash_today` | on when two of their events overlap today |

Pets get a calendar too, if they are members of your household in Calendora —
vet appointments are events like any other.

Use them like any other Home Assistant calendar. Put one on a dashboard, or
trigger an automation:

```yaml
automation:
  - triggers:
      - trigger: calendar
        entity_id: calendar.our_house_robin
        event: start
        offset: "-00:30:00"
    actions:
      - action: notify.mobile_app_robins_phone
        data:
          message: "Starting in half an hour: {{ trigger.calendar_event.summary }}"
```

The next-event sensors are timestamps, so a countdown card works with no
templating and an automation can compare them directly:

```yaml
      - condition: template
        value_template: >
          {{ 0 < (states('sensor.our_house_alex_next_event') | as_datetime
                  - now()).total_seconds() < 3600 }}
```

Repeating events arrive already expanded, so a weekly swimming lesson triggers
every week, an occurrence you skipped stays skipped, and one you moved shows at
its new time.

## The shopping-trip blueprint

Arrive at the shop, your list arrives on your phone, and tapping an item ticks
it off for everybody.

> **Installing Calendora does not set this up.** The blueprint ships inside this
> integration, but Home Assistant does not know a blueprint exists until you
> import it yourself, and it does nothing until you build an automation from it.
> Three separate steps, and the integration can only do the first one for you.
>
> This is worth spelling out because for three releases nobody had done steps 2
> and 3 anywhere, so a blueprint that could not load went unnoticed. Calendora
> now raises a notice under **Settings → System → Repairs** if it finds the
> blueprint missing — which you can dismiss if you do not want the shopping
> notification.

**1. Import it.** Settings → Automations & scenes → Blueprints →
**Import blueprint**, and paste:

```
https://github.com/momoz/calendora-hass/blob/main/blueprints/automation/calendora/shopping_list_on_arrival.yaml
```

**2. Create an automation from it** — one per person per shop. Importing a
blueprint only makes it available; nothing runs until an automation exists.

**Check it works without leaving the house.** Open the automation and press
**Run actions**. It sends the real card — buttons and all — to the phone you
chose. If it cannot, it says why: a notice appears in the **Notifications**
panel in the sidebar telling you whether that person is not opted in or the list
is empty. A dry run never ticks anything off, and never affects a real trip.

**3. Check it is enabled**, under Settings → Automations & scenes. An automation
Home Assistant refuses to load is not listed at all, and the only sign is one
line in the log — which is exactly how the 0.4.0–0.4.2 breakage stayed invisible.

You will need a zone for the shop, the Companion app on the phone, and one of
your Calendora lists. Nothing is ticked automatically — the buttons are yours to
press.

**Five items by default**, adjustable when you import it. The rest are counted in
the message rather than dropped silently — a long list does not fit a watch face.

**Four buttons, always the same four, in the same order.** On iPhone and Apple
Watch you get all four; **Android caps at three and drops "Open list"**, which is
the one you need least there because tapping the card itself already opens it.

**Every tap gets an answer.** Tapping a button ticks the items off and dismisses
the card, so a fresh one comes straight back with whatever is still on the list —
you never have to open the app to find out whether the tap worked. It replaces
the card you just cleared rather than stacking beside it, so there is only ever
one of these waiting for you, and the buttons stay where your thumb expects them.

**If a tick did not save, the card says so.** When Calendora refuses it or cannot
be reached, the next card tells you how many were not saved and keeps them on it,
ready to press again. The one thing it cannot tell you about is a tap your phone
could not send: with no signal in the shop, Home Assistant does not hear it. If
nothing comes back, take it as not saved.

**The list on your Lock Screen.** Where Calendora's shopping Live Activity is
turned on for you, arriving starts it, leaving the shop ends it, and the
notification stays quiet while it is there. If it does not reach your phone, you
get the notification as usual.

**Tell it when the last thing is ticked.** Off by default. Switch on *"Confirm
when the list is done"* and a single quiet card closes the trip out, instead of
the list card simply disappearing on your last tap and leaving you unsure it
took. No buttons, no sound, and it will not wake your watch.

**Leave that one off on Android.** It has no way to arrive quietly there — the
low-importance notification channel it would need has its importance fixed the
first time it is created, and cannot be corrected afterwards — so it would buzz
to tell you the shop is over. That is worse than no card. The blueprint cannot
tell which kind of phone it is sending to, which is why it defaults to off for
everybody rather than guessing.

## The shopping notification on a phone and a watch

**If you wear an Apple Watch, this is designed for your wrist.** With the phone
locked and a paired watch nearby, iOS delivers to the watch and the phone stays
silent — which is the right surface anyway: the buttons appear on a scroll with
no gesture that can fail, and a shopper with a trolley in one hand is exactly
the person wearing one.

**On a locked iPhone the card may show no content.** iOS hides notification
previews on a locked phone by default. We deliberately do not ask you to change
that: the setting is per app, and the app is Home Assistant — turning previews on
for a shopping list would also put every door sensor, camera alert and alarm
message on your lock screen in front of whoever is standing next to you. The
list is one unlock away, and on a watch it is readable without one.

## Known limits

Worth knowing before you build automations on this, rather than discovering
later as flakiness.

### Shared events appear on everybody's calendar

Deliberate, and it surprises people. In Calendora, an event with nobody
specifically attached belongs to the whole household — the bin collection, the
school holidays, a family trip. Those appear on **every** person's calendar as
well as the household one.

There is no "only Robin's own events" calendar, on purpose: the alternative
silently hides half of family life from each person's view. If you need to tell
them apart, a shared event shows `shared_with_household: true` on that person's
next-event sensor.

### Where a new event lands

Add it from a **person's** calendar and it is theirs. Add it from the
**household** calendar and it belongs to everybody — which is what a household
event is, and why it then appears on each person's calendar too.

### Editing a repeating event asks which ones you mean

Change a repeating event and Home Assistant asks: just this one, or this and
everything after? Both do what they say — moving *this* Tuesday leaves the other
Tuesdays alone.

There is no third option for "including the ones that already happened", because
Home Assistant has no way to offer it and this integration will not guess.

**Deleting a repeating event is refused**, by Calendora rather than by us, and
the message says so and tells you to delete it in Calendora instead. Deleting a
one-off works normally.

### You cannot reorder list items

Deliberate. In Calendora, a list's sections are shops. Home Assistant's list is
flat, so dragging an item would either move it to a different shop without
telling you or snap back to where it was. Order comes from Calendora, already
sorted.

### Changes usually arrive in seconds, occasionally in half an hour

Home Assistant holds a live connection to Calendora, so a change made on
someone's phone normally shows up within seconds. If that connection drops it
reconnects on its own, waiting longer between attempts up to five minutes.
Underneath it all there is a slow check every 30 minutes as a safety net — so in
the worst case, where the live connection is broken and cannot re-establish, you
are looking at data up to half an hour old rather than at nothing.

If you are timing something tightly, build on the calendar trigger rather than
on polling a sensor.

### Tags reach your automations

The tags you put on an event in Calendora are **your** tags — another member's
key sees theirs, not yours. They show up in two places:

- On a calendar trigger, as `trigger.calendar_event.tags` — a comma-separated
  string, because Home Assistant turns every event field into text. Test for one
  with `'Vet' in trigger.calendar_event.tags.split(', ')`, not with a bare `in`,
  which would also match a tag called "Vet visit".
- On the calendar entity and the next-event sensor, as a `tags` list.

### Leave by is Calendora's drive time, not live traffic

`leave_by` is the event's start minus the drive time saved on it in Calendora,
which is the same sum Calendora's own "Leave by" line does. Its `travel_from`
attribute says where that drive was worked out from (`home`, an address, or
nothing for a number somebody typed). It does not know where the person is now.
An event with no drive time saved is skipped, so the sensor points at the next
one that has one. Its `words` attribute is Calendora's own sentence —
"Leave home at 6:45 AM · 15 min drive" — ready to hand to a speaker.

### Chores due counts what Calendora calls a chore

A chore is a to-do that repeats, like "Bins out" every Thursday. The sensor
counts the ones due today or earlier — "today" as Calendora sees it for the
person whose key this is — and lists them in its `items` attribute. One-off
to-dos are left out even when they are due. If Calendora's server is older than
the version that marks repeating items, the sensor says **unknown** rather than
a reassuring 0.

### Tonight's dinner needs a key that can read meals

The dinner sensor appears only when your API key has the **meals: read**
permission. Without it the rest of the integration works as before and there is
simply no dinner sensor — make a new key in Calendora with that permission
ticked and use **Reconfigure** to add it.

### The next-event sensor skips what is already happening

`next_event` is the next event to **start**. An event already under way is not
upcoming, so it is not reported — otherwise a countdown card would count upward.
For "what is on right now", use the calendar entity, which is `on` during an
event.

### How much calendar is loaded

Roughly the last month and the next year are kept ready. Browse further out in
the UI and that window is fetched on demand, up to 400 days per request —
Calendora refuses a longer range outright rather than quietly returning part of
it and letting you believe the rest is empty.

### Removing someone from your household

Their calendar and sensor become **unavailable** rather than vanishing. If an
automation names an entity, a silent disappearance becomes a confusing error
much later. Delete them yourself from Settings → Devices & Services → Entities
once you are sure nothing depends on them.

### Updates arrive on HACS's schedule

HACS checks custom repositories for new versions roughly every **48 hours**, and
nothing changes until you apply one. Assume you may be a version behind for a
couple of days.

### Phone presence, if you automate on arrival

**iOS monitors a maximum of 20 geofences.** The Home Assistant Companion App
registers one for every zone you have defined. Past roughly twenty, iOS stops
monitoring the extras and arrival detection degrades — silently, with no error
anywhere. A family app tempts you into a lot of zones; keep the count small and
delete the ones you no longer use.

**There is no CarPlay or Bluetooth-connection sensor on iOS.** That one is
Android-only. Use `sensor.<device>_activity` == `Automotive` to tell that
somebody is driving.

**Background location is coarse.** iOS significant-location-change updates are
roughly every 500 metres or 15 minutes. Precise arrival timing needs a real zone
crossing, not a background fetch.

## If you replace your API key

Rotating a key is the right thing to do if it ever leaks, and it costs you
nothing here.

**Use Reconfigure, not remove-and-re-add.** Settings → Devices & Services →
Calendora → ⋮ → **Reconfigure**, then paste the new key. Your entities,
automations and history stay exactly as they are.

If Calendora stops accepting your key — because it was revoked, or it expired —
Home Assistant notices and asks you for a new one rather than going quietly
stale. It will never keep retrying a rejected key.

## Repository layout

| Path | What |
|---|---|
| `custom_components/calendora/` | the integration |
| `tests/` | the test suite, run by CI on every push |
| `AGENTS.md` | standing rules for anyone — human or agent — working here |
| `docs/HANDOVER.md` | where things stand, what is deliberately unbuilt, what is blocked |
| `CHANGELOG.md` | what changed in each release |
| `docs/API-SURFACE.md` | the Calendora API surface this integration is allowed to use |

## Development

```bash
pip install -r requirements_test.txt
pytest
```

The suite runs against a real Home Assistant, pinned by
`requirements_test.txt`. CI runs it alongside `hassfest` and the HACS action;
all three must be green before a release is tagged.

### Before a release: install it into a real Home Assistant

Tests prove the integration agrees with the API. They cannot tell you it
**loads** — that the config flow completes, that entities appear, that a reload
does not leave a subscription behind. Do this every release; perform it, do not
reason about it.

With a container runtime:

```bash
docker run --rm -p 8123:8123 \
  -v "$PWD/custom_components/calendora:/config/custom_components/calendora:ro" \
  -v "$(mktemp -d):/config" ghcr.io/home-assistant/home-assistant:stable
```

Without one, a Home Assistant installed from PyPI works, but note it needs
`home-assistant-frontend` installed alongside it — **without the frontend
package Home Assistant aborts start-up before it sets up any config entry**,
which looks exactly like the integration failing to load and is not.

What to check, in order:

1. Settings → Devices & Services → Add Integration lists **Calendora**
2. Pasting a key completes the flow and creates an entry in the `loaded` state
3. Entities appear: one calendar per member plus the household, a next-event
   sensor and a clash sensor per member, and one to-do list per active list
4. Reload the entry three times. The entity count must be **identical** each
   time and nothing may go unavailable — a climbing count means a subscription
   is being leaked on unload
5. The log carries no errors from this integration

Use a throwaway Home Assistant, and never commit anything it produced.

### Checking the API against its documentation

```bash
python scripts/verify_api.py          # reads ~/.config/calendora-hass/api-key
```

The test suite proves this integration matches `docs/API-SURFACE.md`. Calendora's
own tests prove its server matches its implementation. **Nothing else tests the
document against the server** — so a wrong field name in the document means a
green build on both sides and a broken integration in production, invisible to
everyone. This script closes that gap, and found four real mismatches the first
time it ran.

Run it against your own household. It reports **structure only** — field names,
types, counts, and whether documented promises hold. It never prints an event
title, a person's name, a date, or your key, so its output is safe to paste into
a bug report. Put your key in `~/.config/calendora-hass/api-key` (or set
`CALENDORA_API_KEY`); keep it outside this repository.

It exits non-zero when the server and the document disagree. When that happens
the fix is to report it, **not** to change the integration to match what was
observed — that is how a document quietly stops being a contract.

> **The brand assets are vendored, not authored here.**
> `custom_components/calendora/brand/` holds Calendora's real mark, rendered from
> the icon the app itself ships. Treat it exactly like `docs/API-SURFACE.md` — do
> not redraw or "improve" it here. Changes are re-rendered from source and
> re-vendored by the maintainer.

## Licence

MIT. See `LICENSE`.
