# calendora-hass — standing rules

A Home Assistant custom integration for **Calendora**, distributed via HACS as a custom
repository (not the default store). Python, async, HA entity platforms.

The rule that outranks everything else here: **you may not work around a missing API.**
This integration is a third-party client of Calendora's public API and nothing else. If the
API cannot do something, that is a finding to report — never a thing to route around.

---

## Gaps are wider than endpoints

A gap is **anything you need from Calendora and do not have** — not just a missing route.
Brand assets, product copy, a token, an unmade decision. Raise it with the maintainer the
moment you notice, in the same breath as the work it blocks. The failure mode is not a badly
worded report; it is a need that arrives as a footnote at the end of a long one, or not at
all.

**Declining to build something is also a gap.** A capability you *chose* not to ship because
the API cannot support it honestly is exactly as reportable as one you were blocked on.
"I couldn't build this" and "I decided not to build this" produce the same silence upstream,
and the silence is the failure — from inside this repo an API limitation reads as a fixed
property of the world, so a closed-looking question never reaches the person who could
reopen it. If you wrote a paragraph explaining why an entity does not exist, that paragraph
is a gap entry. File it.

**A labelled placeholder is not a workaround.** When you are blind to something and say so
— visibly provisional artefact, disclosed everywhere it appears, replaced the moment the
real thing arrives — that is the correct behaviour, and its gap entry reads
`Workaround used: none`. A workaround is reaching a surface you were told not to reach, or
quietly shipping something that *looks* finished and is not. The distinction is the honesty,
not the fact that a stand-in existed.

---

## Home Assistant platform facts and blueprint rules

They live in `.claude/rules/ha-platform.md` and `.claude/rules/blueprints.md`, which load
when you touch `custom_components/`, `tests/` or `blueprints/`. Your training data about HA
is stale: when those files and your instincts disagree, the files win.

---

## Architecture — non-negotiable

- `iot_class: cloud_push`, `integration_type: service`, `config_flow: true`
- **`DataUpdateCoordinator` in push mode** where possible — no `update_interval`; call
  `coordinator.async_set_updated_data()` from the stream/webhook handler. Poll only as a
  fallback.
- Entities subclass `CoordinatorEntity`; override `_handle_coordinator_update()`.
- **Every subscription's unsubscribe is registered** — `entry.async_on_unload(unsub)` for
  config-entry lifetime, `self.async_on_remove(unsub)` for entity lifetime. Leaking these is
  the classic custom-integration bug and it only shows up as a slow leak on someone else's
  box.
- Reauth (`async_step_reauth`) and reconfigure (`async_step_reconfigure`) are **required, not
  optional**. Raise `ConfigEntryAuthFailed` to trigger reauth; raise `UpdateFailed` for
  transient errors.
- One config entry per household. `async_set_unique_id` on the household id — never on a
  hostname or an IP.
- `PARALLEL_UPDATES` set in every platform module.
- **`entity_id`, never `device_id`**, anywhere a user-configurable entity is referenced.

## HACS

- Layout: `custom_components/calendora/` — exactly one integration directory.
- `hacs.json` at the repo root; `manifest.json` needs `version` (HACS errors without it).
- **Ship GitHub releases.** Without them HACS installs from the default branch as a rolling
  install and update detection is unreliable. Tag name must equal `manifest.json`'s
  `version`.
- CI runs `home-assistant/actions/hassfest` and `hacs/action` on every PR. Both green before
  any release.
- **This repo is public.** Nothing from the private Calendora repo is copied here except
  deliberately vendored artefacts — currently `docs/API-SURFACE.md` and the brand assets in
  `custom_components/calendora/brand/`. Each records its origin in a header and is
  **re-copied from source, never edited here.** No credentials, no internal URLs, no schema
  dumps, no screenshots containing real family data.

## How to report

Reports are read by the product owner, not by another engineer. Format, every time:

1. **First line: one word — `GREEN`, `BLOCKED`, or `DECIDE`.**
   - `GREEN` — shipped, nothing needed.
   - `BLOCKED` — something is needed from the other repo. Include the request verbatim,
     ready to paste.
   - `DECIDE` — a product decision only the owner can make.
2. **Then three sentences at most**, in plain language. What changed, and what it means for
   the family using the app. No file paths, no symbol names, no version numbers.
3. **If `DECIDE`:** name the options, give each a one-line consequence, and say which you
   recommend and why. Never ask an open-ended question, and never hand over a technical
   trade-off without translating it into something a user would feel.
4. **Then a line of dashes.** Everything technical goes below it — file names, test output,
   reasoning. Assume nobody reads below the line, and that this is fine.

The same applies to a gap entry: its summary line must make sense to somebody who has never
opened this repository.

## Mistakes ledger — `MISTAKES.md`

**Mike's standing rule, 2026-08-13, for every agent in this project.** Keep `MISTAKES.md` at
this repo's root. Every time you make a mistake — a wrong assumption, code that shipped broken,
time spent down the wrong path, a fix that turned out not to be the fix — add an entry before
moving on. Two things per entry, nothing else:

- **What the mistake was.** Concrete: what you assumed or did, what actually happened, what it
  cost. Not a general lesson — the next reader needs the specific wrong turn, not a maxim they
  already agree with.
- **The actual fix.** What really solved it — not the first thing you tried if that one didn't
  work.

Read it before starting work in an area it already covers. The point is not paying for the same
mistake twice.

## Way of working (Mike, 2026-12-30)

Where this conflicts with anything else in this file, this wins.

Mike, 2026-12-30: the Commander runs the Calendora build. At the start of every piece of work read
/Users/mjolsen/dev/calendora-commander/AGENT-GUIDE.md and follow it.

- **Testing:** `docs/TESTING.md`. **Where things stand:** `docs/HANDOVER.md`, "Current state".
- **One feature at a time.** When it is built, tested and shipped, run `/checkpoint` and stop.
  Don't plan or explore the next one. Small fixes, security patches and anything broken live
  need no spec; what already needs Mike's approval still does.
- **Every feature ends with the completion message from `/checkpoint`**, as the last message.
- Don't read old handoffs or transcripts unless a task needs a specific fact.

## Never block on CI

Push, then check **once**:

```bash
gh run list --limit 1 --json databaseId,headSha,status,conclusion
```

If it is `queued` or `in_progress`, **stop and report** — "pushed `<sha>`, CI running" is a
complete and correct status. Do not poll, do not `gh run watch`, do not sleep in a loop.
Waiting on CI is not work, and it is not a reason to stop either: **never idle while
anything in your court has work in it.** Blocked is a property of one item, never of you —
note the blocker where the owner will see it and take the next item. Only stop when the
court is genuinely empty, and then say "court empty, nothing to work" out loud; going quiet
is indistinguishable from being stuck. (The old "idle is fine" was rescinded 2026-08-08.)

When a run has finished and failed, the command that helps is:

```bash
gh run view <id> --log-failed
```

Read the failure, fix it, push again. `watch` blocks a whole turn to tell you what one
`list` would have.

## Writing

Comments explain **why**, not what. The Calendora repo's house style is a short reasoned
block above anything non-obvious, especially where a simpler approach was tried and failed —
match it. A comment that restates the code is noise; a comment that records the failure that
shaped it is the thing worth having.
