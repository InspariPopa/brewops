---
name: add-drink-type
description: Add a new supported drink to BrewOps end to end, so it validates on the API, appears in the dashboard dropdowns, and counts in the stats. Also covers changing a drink's display label. Use when someone asks to support a new drink (for example "add Flat White"), or to rename how a drink is shown in the UI.
---

# Add a drink type to BrewOps

BrewOps is database-driven: the list of valid drinks lives in exactly one place,
and the API validation, the dashboard dropdowns, and the stats all read from it.
Adding a drink is a small change, but it must go in the right place and be applied
to the database, or it will silently fail to show up.

## Steps

1. Open `src/brewops/db/schema.py` and find the `DRINK_TYPES` list.
2. Add one tuple, `(name, label)`:
   - `name` is the machine-readable key: lowercase, underscores, no spaces (e.g. `flat_white`).
   - `label` is what people read in the UI (e.g. `Flat White`).
3. Apply the change to the database by reseeding:
   ```
   uv run seed
   ```
4. Run the tests: `uv run pytest`. They derive the drink count from `DRINK_TYPES`, so
   they should pass untouched. If one fails, a test has a hardcoded drink assumption;
   fix the test rather than skipping it.
5. Verify it end to end against the real API, and don't assume. Use `uv run python`
   for the requests below (plain `curl` is an alias in PowerShell).
   - Get the app up: if http://localhost:8123/api/drink-types already answers, reuse
     that server, since it reads the database live. Otherwise run `uv run start`
     (it blocks, so run it in the background) and stop it when you are done.
     Starting a second copy fails with "address already in use".
   - `GET /api/drink-types` lists the new drink. The "Log a brew" dropdown is filled
     from this endpoint, so this is the dropdown check.
   - `POST /api/brews` with `{"machine_id": 1, "drink_type": "<name>", "timestamp": "2026-08-01T09:00:00"}`
     returns `{"status": "logged"}`. The `timestamp` is required.
   - `GET /api/stats` shows the drink in `per_drink` with count 1.
   - The same POST with a made-up `drink_type` returns 400.
6. Remove your test brew by running `uv run seed` once more.
7. Report what you changed and the evidence you saw: the drink in `/api/drink-types`,
   the stats count, the 400 for an unknown drink, and the passing test run.

## Changing only a label

To change how a drink is displayed (for example "Hot water" to "Boiling water"),
edit the `label` in `DRINK_TYPES` and keep the `name`. Everything stored on brew rows
uses `name`, so existing history keeps counting under the new label. Then:

- Search the repo (excluding `data/` and `.venv`) for the old label text and update any
  other places that quote it, such as comments or scripts.
- Do steps 3 to 5: reseed, run the tests, and check that `/api/drink-types` and
  `/api/stats` show the new label with the existing counts unchanged.
- Skip the test-brew POST, the unknown-drink 400 check, and the final reseed, since
  nothing new is being logged.
- Report the new label as seen in the API.

## Gotchas

- Drinks are defined **only** in `DRINK_TYPES` in `src/brewops/db/schema.py`. Everything
  else (API validation, dropdowns, stats) reads from the database — never hardcode a
  drink anywhere else, including tests.
- The edit does nothing until you run `uv run seed`. That step is what writes it to the DB.
- `uv run seed` rebuilds the database from the sample CSVs in `data/inbox/`, so it also
  clears any brews you logged by hand. That's expected.
- `name` is the stable key stored on every brew (`brew_events.drink_type`); `label` is
  display-only. Never rename an existing `name` — it would orphan existing brew rows.
- Change only `DRINK_TYPES`. Don't rewrite `init_db` or other code to make a label or
  drink stick; reseeding already does that.

## Version

0.2.0
