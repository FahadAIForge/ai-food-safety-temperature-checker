# PREVIEW — AI Food Safety Temperature Checker (Sat 5 Dec 2026, 21:00 PST = Sun 6 Dec 10:00 PKT)

Prepared 2026-12-04 ~09:00 PST (proactivity research run). Deliver to Fahad TONIGHT
(Fri 4 Dec ~21:01 PST) ONLY AFTER the AI Appointment Waitlist Filler post is confirmed
live — do not deliver at midday, tonight's post comes first. Objection window closes
Sat 5 Dec morning build; silence = build Sat morning, test, post on time.

## The pick

**AI Food Safety Temperature Checker — CTA DM "SAFE" (verified fresh 2026-12-04: 0 hits
for DM "SAFE" / DM "TEMP" in posts-log; the used-CTA list has no SAFE).**

A restaurant's fridge creeps up to 47°F at lunch and nobody notices until the
inspector does — or a customer gets sick. This workflow reads the day's temperature
log, checks every unit against the FDA Food Code, and tells the manager exactly
what to keep, what to chill now, and what must go in the bin — before service, not
after the complaint.

## Concept (trigger / input / output)

- **Trigger:** a daily log-submission webhook (the day's readings, submitted at close)
  — a scheduled daily check, unlike the cancellation webhook of Waitlist Filler.
- **Input:** the day's temperature log (JSON): unit, food, temp in °F, hours already
  spent in the danger zone, cooling start time + readings for cooling batches.
  NO Google Sheets (VM egress proxy blocks Sheets); plain Webhook POST JSON.
- **Mechanism:** Code checks every reading deterministically against FDA Food Code
  thresholds — cold holding 41°F or below = SAFE; hot holding 135°F or above = SAFE;
  freezer 0°F or below = SAFE; anything 41–135°F is in the danger zone and its
  cumulative clock counts. Over 4 hours in the zone = DISCARD (reheating does NOT
  reset the clock). Cooling is two-stage: 135→70°F within 2 hours, then 70→41°F
  within 4 more hours (6 total). Miss stage 1 → reheat to 165°F and restart the
  clock, or discard; miss the 6-hour total → DISCARD, no reheat exception. A blank
  temp or missing unit = excluded + UNKNOWN flag, never guessed. AI writes ONLY the
  corrective-action brief for flagged units — it never invents a temp, a time, or a
  reading, and nothing is auto-discarded or auto-served; the manager decides.
- **Output:** a daily food-safety report — SAFE / ACTION / DISCARD / UNKNOWN per unit,
  with the exact rule cited for each verdict, plus the AI corrective-action brief
  for flagged units. If a reading is missing, the report says so — a blank log is
  reported, never filled in.
- **Firsts:** first food-safety / temperature problem; first time-series threshold
  logic (cumulative hours in a band + two-stage cooling clocks); first project
  whose verdicts cite a published regulation section for every line.

## Distinctness check (vs all used projects)

Used, never repeat: Router, Chaser, Booker, Triage, Order-Taker, Hiring-Screener,
Quote-Estimator, Warranty-Checker, Review-Reply, Stock-Reorder (dropped),
Invoice-Auditor, Rota-Builder, Waste-Saver, Price-Watcher, Route-Optimizer,
Payroll-Checker, Renewal-Watcher, Cash-Flow-Forecaster, Menu-Profitability,
Waitlist-Filler (tonight). Closest neighbours: (1) Expiry & Waste Saver — tracks
USE-BY DATES on stock; this checks LIVE TEMPERATURES against a regulation, no
dates, no stock counts. (2) Menu Profitability — also a cafe/restaurant report,
but it classifies dishes by margin; this classifies units by safety thresholds,
different maths, different stakes. (3) Invoice Auditor — also cites a rule per
line, but it audits supplier prices; this audits temperatures over time.
Distinct on all three axes: trigger (daily log submission), input (temp readings
+ time-in-zone + cooling clocks), output (SAFE/ACTION/DISCARD safety report with
corrective actions).

## Hook + stats (verified 2026-12-04)

Hook: "The fridge was at 47°F by lunch. Nobody noticed — until the inspector did."

- **USE (primary source):** CDC, Burden of Foodborne Illness (2011 estimates, still
  the figure CDC cites): each year roughly **1 in 6 Americans (48 million people)
  gets sick, 128,000 are hospitalized, and 3,000 die** of foodborne diseases.
  https://archive.cdc.gov/www_cdc_gov/foodborneburden/2011-foodborne-estimates.html
  Frame as US CDC estimates — NOT a rate for any one restaurant; most cases are
  never linked to a single kitchen.
- **USE (primary source, the rule itself):** FDA Food Code — cold holding 41°F or
  below, hot holding 135°F or above; danger zone 41–135°F; food held in the zone
  over 4 hours is discarded; cooling 135→70°F in 2 hours, then to 41°F within 6
  hours total. Cite as the model code states adopt (local rules can vary slightly)
  — the workflow checks the Food Code numbers, not any one county's variant.
- **DO NOT USE:** any "X% of restaurants fail inspection" or vendor food-safety
  cost figures — none verified. The post's only numbers are the CDC burden figures
  and the Food Code thresholds themselves.
- **Framing guard:** the workflow does not claim to prevent food poisoning — it
  catches out-of-range temperatures and missed cooling clocks before service, so
  the manager can act. Say that plainly.

## Test fixtures (food-safety-tests.json — all 5 recomputed in Python 2026-12-04, every verdict matches)

Demo business: Spice House restaurant. Daily log Sat 5 Dec.
- **A** Full day log, 6 units — Walk-in fridge 38°F SAFE; Freezer −2°F SAFE; Hot well
  (soup) 142°F SAFE; Salad prep 47°F, 2.5h in zone → ACTION (chill now, re-check in
  30 min; under 4h so still saveable); Cooling batch (chicken stock) 135→70°F in
  1h45m, 70→41°F in 5h30m total → SAFE, both stages pass; Cooked rice 118°F, 4.5h
  in zone → DISCARD (over 4h; reheating does not reset the clock). Result: 4 SAFE
  (incl. cooling batch), 1 ACTION, 1 DISCARD.
- **B** Cooling misses stage 1 — soup 135→78°F at the 2-hour mark (missed 70°F) →
  REHEAT-RESTART: reheat to 165°F and restart the cooling clock, or discard.
- **C** Cooling misses the 6-hour total — reached 70°F in 1.5h (stage 1 PASS) but
  still 48°F at 6 hours (missed 41°F) → DISCARD, no reheat exception.
- **D** Blank entry — walk-in fridge temp blank / sensor missing: excluded from the
  SAFE count + UNKNOWN flag, manual check required, never guessed.
- **E** Exact boundaries — cold unit at exactly 41°F = SAFE (41 or below); hot unit
  at exactly 135°F = SAFE (135 or above); prep unit at 42°F for 30 min = ACTION
  (inside the zone, clock started).

## Workflow sketch (~13 nodes + sticky)

Daily Log Webhook POST /foodsafety (temp log JSON — NOT Google Sheets) → Validate
Log → Check Holding Temps (Code, FDA thresholds) → Track Danger-Zone Clocks
(Code, cumulative hours) → Check Cooling Stages (Code, 2h + 6h clocks) → Route:
SAFE / ACTION / DISCARD / UNKNOWN → Draft Corrective Actions (AI/Groq, flagged
units only) → Build Safety Report → Respond. No food auto-discarded, no message
sent, no money moves.

## Build-run notes

- Build from this preview + food-safety-tests.json; run all 5 live tests and use
  ACTUAL results only in the post text.
- Single wide 1080-height white/light screenshot only, NO close-ups.
- Publish Sat 5 Dec 21:00 PST (= Sun 6 Dec 10:00 PKT) with CTA DM "SAFE".
- Same-day public FahadAIForge repo ai-food-safety-temperature-checker (GitHub
  sign-in always Continue with Google, ff9559644@gmail.com — never the password form).
- No dual-source (ChatGPT + Claude) ideation for this pick — do not claim it.
- Staged: ~/workspace/linkedin/staged/2026-12-05-food-safety-temp/FOODSAFETYPREVIEW.md
  + food-safety-tests.json. Never repeat any used project listed above.
