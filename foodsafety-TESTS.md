# AI Food Safety Temperature Checker — Live Tests

Workflow: **AI Food Safety Temperature Checker** (`F00dS4fetyChk12`)
Webhook: POST `https://chuck-jumbo-compress.ngrok-free.dev/webhook/foodsafety`
Demo business: **Spice House restaurant**. Daily log Sat **2026-12-05**.
Verdicts are deterministic Code against FDA Food Code thresholds, never AI
arithmetic: cold holding 41°F or below SAFE; hot holding 135°F or above
SAFE; freezer 0°F or below SAFE; danger zone 41–135°F, over 4 hours =
DISCARD (reheating does not reset the clock); cooling 135→70°F within
2 hours, then to 41°F within 6 hours total — miss stage 1 = reheat to
165°F and restart, or discard; miss the 6-hour total = DISCARD, no
reheat exception. Blank temp / missing reading = excluded + UNKNOWN,
never guessed. AI writes ONLY the corrective-action brief for flagged
units — nothing is auto-discarded or auto-served. Groq spacing: B ran
only 19s after A (the background script started right after the manual A
run — no 429 occurred, but the 75s rule was not kept for that gap);
B→C 78s, C→D (re-run after the flap) ~5 min, D→E 75s. Lesson: run
test A through the script too, or sleep before the first scripted test.

Fixtures: `food-safety-tests.json` (re-verified independently in Python +
by running the workflow's own Code JS offline in Node before import).
Payloads: `tests/test-{a..e}.json`. Responses:
`tests/test-{a..e}.response.json`.

## A — full day log, 6 units — PASS
- Input: Walk-in fridge 38°F, Freezer −2°F, Hot well (soup) 142°F,
  Salad prep 47°F / 2.5h in zone, Cooling batch (chicken stock)
  135→70°F in 1h45m and to 41°F in 5h30m total, Cooked rice 118°F /
  4.5h in zone.
- Live result (HTTP 200, 5.52s): **4 SAFE** (fridge, freezer, hot well,
  cooling batch), **1 ACTION** (salad prep — chill now, re-check in
  30 min), **1 DISCARD** (cooked rice — over 4h; reheating does not
  reset the clock).
- AI (real Groq call): "Salad prep table: Chill immediately and re-check
  temperature in 30 minutes. Cooked rice: Discard the food now."

## B — cooling misses stage 1 → REHEAT-RESTART — PASS
- Input: Cooling batch (soup) 135→78°F at the 2-hour mark (missed 70°F).
- Live result (HTTP 200, 3.22s): **REHEAT-RESTART**.
- AI (real Groq call): "Reheat the soup to 165°F now, then restart the
  cooling clock; if the reheating and restart cannot be completed within
  the next 2 hours, discard the batch."

## C — cooling misses the 6-hour total → DISCARD — PASS
- Input: Cooling batch (soup) reached 70°F in 1.5h (stage 1 PASS) but
  still 48°F at 6 hours (missed 41°F).
- Live result (HTTP 200, 3.79s): **DISCARD** — no reheat exception.
- AI (real Groq call): "Discard the cooling soup batch now; remove it
  from service and dispose of it by the end of the current shift."

## D — blank reading excluded + UNKNOWN — PASS
- Input: Walk-in fridge temp blank / sensor missing.
- Live result (HTTP 200, 4.34s): **UNKNOWN** — excluded from the SAFE
  count, manual check required, never guessed.
- AI (real Groq call): "Walk-in fridge – UNKNOWN: Perform an immediate
  manual temperature check of the unit and its sensor and verify proper
  operation before any service begins today."
- Note: the first attempt at D hit a tunnel 404 (VM restart flap) and
  the background test runner was interrupted by a runtime restart before
  D/E ran; D was re-run cleanly after the watchdog repair (STACK OK,
  tunnel 200) — no response was ever saved from the failed attempt, so
  there was no duplicate execution to reconcile.

## E — exact boundaries — PASS
- Input: Cold unit at exactly 41°F, Hot unit at exactly 135°F, Prep
  unit at 42°F for 30 min.
- Live result (HTTP 200, 1.95s): **41°F SAFE** (41 or below),
  **135°F SAFE** (135 or above), **42°F / 30 min ACTION** (inside the
  danger zone, clock started).
- AI (real Groq call): "Prep unit – Chill now; re-check temperature in
  30 minutes."

## Summary
5/5 live tests PASS on the public webhook (Sat 5 Dec 2026, 15:32–15:40
UTC / 07:32–07:40 PST). Every verdict, count and flag matches the
fixtures exactly. Corrective-action briefs came from real Groq calls (all
5 tests); the AI never invented a temp, a time or a reading. No
Gmail/Sheets nodes. Nothing auto-discarded, nobody messaged, no money
moves.

## Build notes (for the next run)
- **JS `Number(null)` is 0, not NaN.** The first offline check caught
  test D coming back SAFE: `Number(null)` returns 0, so a blank temp
  read as 0°F and passed the cold check. The fix: `num()` in both Code
  nodes now returns null for null / undefined / '' before calling
  `Number()`. The Python recompute already handled None correctly, which
  is why Python passed and Node failed — the offline Node check earned
  its keep. Always run test-logic.js before import.
- **Verdict order:** cooling verdicts are computed after holding verdicts,
  so the report table initially listed the cooling batch last. Both Code
  nodes now carry the reading's original index (`idx` / `_idx`) and the
  cooling node re-sorts verdicts back into log order before counting.
- The AI prompt asks for PLAIN TEXT only (no JSON), so no literal `}}`
  can appear inside the prompt string — n8n's expression parser ends
  the expression at the first `}}`. Parse Brief has a deterministic
  fallback brief built from computed data only, used if the AI returns
  nothing. The flagged units are passed to the AI as a pre-formatted
  plain-text summary (`flaggedSummary`), never as raw JSON.
- `n8n import:workflow` with an `id` in the JSON updates that workflow
  in place (new version); without an `id` it creates a duplicate. The
  import wipes the workflow's `webhook_entity` row and deactivates it —
  re-insert the row and re-activate after every import, then restart n8n
  (repair.sh) and verify the row survived.
- Groq spacing: keep live tests 75s+ apart; the 8K TPM limit bites
  when calls bunch up.
