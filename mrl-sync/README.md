# MRL sync — LAB TUBE

Keeps the Madinah Regional Laboratory (MRL) send-out tests in `data.json` in step with the MRL catalogue
(https://github.com/mrltam/mrl-pulse → `data/tests.json`). Runs automatically every 3 days.

- `decisions.json` — one decision per MRL entry: `add` (shown in LAB TUBE), `panel` (allergen panel shown as one test), `member` (allergen inside a panel), `dup` (already done at the MCH lab or covered by a local test, so not shown).
- `sync.py` — `python3 mrl-sync/sync.py <mrl tests.json> [--apply]`. It adds or removes tests and updates specimen/tube/TAT, and writes a report (`last-sync.json`) that only the admin sees in the app (Tools). No public notice is posted. New MRL entries without a decision are reported as `undecided`.
- `last-sync.json` — report of the last run.

Live availability (green = available / red = unavailable) is read by the app directly from MRL every 2 minutes, so it is not stored here.

- `snapshot.json` — the MRL values last applied to each test. Specimen/tube/TAT are only changed when MRL itself changes them, so edits made by the admin in the app are kept.
- A test whose "Sent to Regional Lab (MRL)" box was unticked in the app keeps `xmid` instead of `mid`: the sync never re-adds or updates it, and the app shows it as a normal available test.
