# Testing

Where this conflicts with an older testing rule, this page wins (Mike, 2026-12-30).

## Order, cheapest first

If a step fails, stop, fix it, and repeat only that step.

1. Types and lint: none set up here. `hassfest` and the HACS check run on GitHub.
2. The tests for the changed code, from the table below.
3. The full check: `.venv/bin/pytest -q`, about ten seconds.
4. A throwaway Home Assistant, before a release: README, "Before a release".
5. A real phone, for the shopping card. Only Mike can do this one.

## Which code triggers which tests

All in `tests/`.

| Changed | Run |
|---|---|
| `binary_sensor.py` | `test_binary_sensor.py` |
| `sensor.py` | `test_sensor.py test_producer_entities.py` |
| `calendar.py` | `test_calendar.py test_calendar_write.py test_calendar_write_through_home_assistant.py test_member_calendars.py` |
| `todo.py` | `test_todo.py` |
| `api.py` | `test_api.py test_init.py test_todo.py test_shop_trip.py` |
| `coordinator.py`, `__init__.py` | `test_init.py test_sensor.py test_producer_entities.py` |
| `config_flow.py` | `test_config_flow.py test_options_flow.py test_opt_in.py` |
| `push_budget.py` | `test_push_budget.py test_shop_blueprint_behaviour.py` |
| `shop_trip.py` | `test_shop_trip.py` |
| `blueprint_check.py` | `test_blueprint_check.py` |
| The shopping blueprint | `test_shop_blueprint.py test_shop_blueprint_behaviour.py test_shop_trip.py test_blueprint_configures.py` |
| `docs/API-SURFACE.md`, `fixtures/` | `test_contract_fixtures.py test_vendored_contract_is_current.py test_producer_entities.py`, then `scripts/verify_api.py` |
| `manifest.json`, `CHANGELOG.md` | `test_manifest.py` |
| `scripts/verify_release_artifact.py` | `test_release_artifact.py` |
| `requirements_test.txt` | the full check, in a fresh environment built the way CI builds it |

## Rules

- Run only the tests the change can break.
- The `tester` agent runs once per finished piece, not after every edit. While
  writing, run only the test file you are writing, at most three times per piece.
- One full check per release, never skipped, and not repeated on code that
  already passed.
- **One pytest process at a time.** Every process shares one config folder, so
  parallel runs delete each other's files and fail falsely.
- A failing test may be re-run once, alone, without a change: a busy Mac causes
  false failures. If it fails again, it is real.
- At most two fix attempts per failure. Then stop and tell Mike the cause and
  the options.
- Break code on purpose only for a new guard on access, data writes, money or
  sign-in, once per guard.
- Full logs go to a file in `.work/`. Only the result line and the failures come
  into the conversation. Read several files in one command.
