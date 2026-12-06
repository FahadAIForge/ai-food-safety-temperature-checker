# AI Food Safety Temperature Checker

A restaurant's fridge creeps up to 47°F at lunch and nobody notices until
the inspector does — or a customer gets sick. This n8n workflow reads the
day's temperature log, checks every unit against the FDA Food Code, and
tells the manager exactly what to keep, what to chill now, and what must
go in the bin — before service, not after the complaint.

## What it does

A restaurant POSTs its daily temperature log (JSON): unit, type (cold /
hot / freezer / cooling), temp in °F, hours already spent in the danger
zone, cooling-stage readings. The workflow:

1. **Validates the log** — business, log date and a non-empty readings
   array are all required.
2. **Checks holding temps** (Code, FDA Food Code) — cold 41°F or below
   SAFE, hot 135°F or above SAFE, freezer 0°F or below SAFE; anything
   41–135°F is in the danger zone and its cumulative clock counts.
3. **Checks cooling stages** (Code, two-stage clock) — 135→70°F within
   2 hours, then to 41°F within 6 hours total. Miss stage 1 → reheat to
   165°F and restart the cooling clock, or discard; miss the 6-hour
   total → DISCARD, no reheat exception.
4. **Routes on flagged units** — if any unit is not SAFE, Groq AI writes
   ONLY the corrective-action brief for the flagged units.
5. **Outputs a daily food-safety report** (HTML + JSON) — SAFE / ACTION /
   DISCARD / REHEAT-RESTART / UNKNOWN per unit, with the exact FDA Food
   Code rule cited for each verdict. If a reading is missing, the report
   says so — a blank log is reported, never filled in.

Blank temp or missing unit = excluded + UNKNOWN, never guessed. Nothing
is auto-discarded or auto-served — the manager decides. No money moves.

## Workflow

13 nodes (12 + sticky note): Daily Log Webhook → Validate Log →
Check Holding Temps → Check Cooling Stages → Route: Has Flagged? →
Draft Corrective Actions (AI/Groq) → Parse Brief → Merge → Build Safety
Report → Respond, plus a Clean Brief branch for the all-SAFE case and a
Groq Chat Model node (`openai/gpt-oss-120b`).

No Gmail/Sheets nodes (the VM's egress proxy blocks Google APIs).

## Live tests — 5/5 PASS

Demo restaurant (Spice House), daily log Sat 5 Dec 2026, public webhook.
Full results in `foodsafety-TESTS.md`.

| Test | Log | Result |
| --- | --- | --- |
| A | Full day log, 6 units | **4 SAFE** (fridge 38°F, freezer −2°F, hot well 142°F, cooling batch both stages pass), **1 ACTION** (salad prep 47°F / 2.5h — chill now), **1 DISCARD** (cooked rice 118°F / 4.5h — over 4h) |
| B | Cooling misses stage 1 | Soup still 78°F at 2h → **REHEAT-RESTART** (reheat to 165°F and restart, or discard) |
| C | Cooling misses the 6-hour total | Reached 70°F in 1.5h but still 48°F at 6h → **DISCARD**, no reheat exception |
| D | Blank reading | Walk-in fridge temp blank → **UNKNOWN**, excluded from the SAFE count, never guessed |
| E | Exact boundaries | 41°F **SAFE**, 135°F **SAFE**, 42°F for 30 min **ACTION** |

## Why it matters

- CDC, Burden of Foodborne Illness (2011 estimates, still the figure CDC
  cites): each year roughly **1 in 6 Americans (48 million people) gets
  sick, 128,000 are hospitalized, and 3,000 die** of foodborne diseases.
  Those are US estimates, not a rate for any one restaurant.
- FDA Food Code: cold holding 41°F or below, hot holding 135°F or above;
  danger zone 41–135°F; food held in the zone over 4 hours is discarded;
  cooling 135→70°F in 2 hours, then to 41°F within 6 hours total.

This workflow catches out-of-range temperatures and missed cooling clocks
before service — it does not claim to prevent food poisoning.

## Files

- `foodsafety.json` — the n8n workflow (import with `n8n import:workflow`)
- `build-food-safety.py` — builds `foodsafety.json`
- `gen-tests.py` — generates the 5 test payloads from `food-safety-tests.json` and
  re-verifies every expected verdict independently in Python
- `test-logic.js` — runs the workflow's own deterministic Code JS offline in Node
  against all 5 fixtures
- `run-food-safety-tests.sh` — live tests B–E against the public webhook (75s apart)
- `foodsafety-TESTS.md` — full live-test results
- `post-text-foodsafety.txt` — the LinkedIn post text
- `tests/` — 5 test payloads + 5 live responses

## LinkedIn

Posted Sat 5 Dec 2026, 21:00 PST. DM **"SAFE"** for a walkthrough.
