#!/usr/bin/env python3
"""Generate the 5 live-test payloads for AI Food Safety Temperature Checker
and recompute every expected verdict independently in Python.

Rules (FOODSAFETYPREVIEW.md + food-safety-tests.json, FDA Food Code):
  cold <= 41F SAFE; hot >= 135F SAFE; freezer <= 0F SAFE; danger zone
  41-135F; over 4h in the zone = DISCARD (reheating does NOT reset the
  clock); under 4h in the zone = ACTION (chill now, re-check in 30 min).
  Cooling two-stage: 135->70F within 2h, then to 41F within 6h total.
  Miss stage 1 (still above 70F at 2h) = REHEAT-RESTART (reheat to 165F
  and restart, or discard); miss the 6h total = DISCARD, no reheat
  exception; both stages pass = SAFE. Blank temp / missing reading =
  excluded + UNKNOWN, never guessed.
  NOTE on the cooling clock: stage1_hours is the hours taken to reach
  stage1_to_f; a batch is only a stage-1 miss once 2 hours have passed
  with the temp still above 70F. A batch still under its clocks with the
  temp above 41F is ACTION (keep cooling, re-check at the 6h mark).
Demo business: Spice House restaurant. Daily log Sat 5 Dec 2026.
"""
import json
import os

STAGED = "/home/hatch/workspace/linkedin/staged/2026-12-05-food-safety-temp"
OUTDIR = STAGED + "/tests"
os.makedirs(OUTDIR, exist_ok=True)

BUSINESS = "Spice House restaurant"
LOG_DATE = "2026-12-05"


def num(v):
    if v is None or isinstance(v, bool):
        return None
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n == n and abs(n) != float("inf") else None


def verdict_holding(r):
    unit = str(r.get("unit") or "Unknown unit")
    typ = str(r.get("type") or "").lower().strip()
    temp = num(r.get("temp_f"))
    hours = num(r.get("hours_in_zone"))
    h = hours if hours is not None else 0
    if typ != "cooling" and temp is None:
        return (unit, "UNKNOWN")
    if typ == "cold":
        if temp <= 41:
            return (unit, "SAFE")
        if temp <= 135:
            return (unit, "DISCARD" if h > 4 else "ACTION")
        return (unit, "ACTION")
    if typ == "hot":
        if temp >= 135:
            return (unit, "SAFE")
        if temp > 41:
            return (unit, "DISCARD" if h > 4 else "ACTION")
        return (unit, "ACTION")
    if typ == "freezer":
        if temp <= 0:
            return (unit, "SAFE")
        if temp <= 41:
            return (unit, "ACTION")
        return (unit, "DISCARD" if h > 4 else "ACTION")
    return (unit, "UNKNOWN")


def verdict_cooling(r):
    unit = str(r.get("unit") or "Unknown unit")
    s1h = num(r.get("stage1_hours"))
    s1f = num(r.get("stage1_to_f"))
    th = num(r.get("total_hours"))
    tf = num(r.get("total_to_f"))
    if s1h is None or s1f is None or th is None or tf is None:
        return (unit, "UNKNOWN")
    if s1f > 70 and s1h >= 2:
        return (unit, "REHEAT-RESTART")
    if tf > 41 and th >= 6:
        return (unit, "DISCARD")
    if tf <= 41 and th <= 6:
        return (unit, "SAFE")
    return (unit, "ACTION")


def check(payload):
    verdicts = []
    for r in payload["readings"]:
        if str(r.get("type") or "").lower().strip() == "cooling":
            verdicts.append(verdict_cooling(r))
        else:
            verdicts.append(verdict_holding(r))
    counts = {"SAFE": 0, "ACTION": 0, "DISCARD": 0, "REHEAT-RESTART": 0, "UNKNOWN": 0}
    for _, v in verdicts:
        counts[v] += 1
    flagged = [u for u, v in verdicts if v != "SAFE"]
    return verdicts, counts, flagged


PAYLOADS = {
    "a": {"business": BUSINESS, "log_date": LOG_DATE, "readings": [
        {"unit": "Walk-in fridge", "type": "cold", "temp_f": 38},
        {"unit": "Freezer", "type": "freezer", "temp_f": -2},
        {"unit": "Hot well (soup)", "type": "hot", "temp_f": 142},
        {"unit": "Salad prep table", "type": "cold", "temp_f": 47, "hours_in_zone": 2.5},
        {"unit": "Cooling batch (chicken stock)", "type": "cooling",
         "stage1_hours": 1.75, "stage1_to_f": 70, "total_hours": 5.5, "total_to_f": 41},
        {"unit": "Cooked rice", "type": "hot", "temp_f": 118, "hours_in_zone": 4.5},
    ]},
    "b": {"business": BUSINESS, "log_date": LOG_DATE, "readings": [
        {"unit": "Cooling batch (soup)", "type": "cooling",
         "stage1_hours": 2, "stage1_to_f": 78, "total_hours": 2, "total_to_f": 78},
    ]},
    "c": {"business": BUSINESS, "log_date": LOG_DATE, "readings": [
        {"unit": "Cooling batch (soup)", "type": "cooling",
         "stage1_hours": 1.5, "stage1_to_f": 70, "total_hours": 6, "total_to_f": 48},
    ]},
    "d": {"business": BUSINESS, "log_date": LOG_DATE, "readings": [
        {"unit": "Walk-in fridge", "type": "cold", "temp_f": None},
    ]},
    "e": {"business": BUSINESS, "log_date": LOG_DATE, "readings": [
        {"unit": "Cold unit", "type": "cold", "temp_f": 41},
        {"unit": "Hot unit", "type": "hot", "temp_f": 135},
        {"unit": "Prep unit", "type": "cold", "temp_f": 42, "hours_in_zone": 0.5},
    ]},
}

EXPECTED = {
    "a": {"verdicts": [("Walk-in fridge", "SAFE"), ("Freezer", "SAFE"),
                       ("Hot well (soup)", "SAFE"), ("Salad prep table", "ACTION"),
                       ("Cooling batch (chicken stock)", "SAFE"),
                       ("Cooked rice", "DISCARD")],
          "counts": {"SAFE": 4, "ACTION": 1, "DISCARD": 1, "REHEAT-RESTART": 0, "UNKNOWN": 0},
          "flagged": ["Salad prep table", "Cooked rice"]},
    "b": {"verdicts": [("Cooling batch (soup)", "REHEAT-RESTART")],
          "counts": {"SAFE": 0, "ACTION": 0, "DISCARD": 0, "REHEAT-RESTART": 1, "UNKNOWN": 0},
          "flagged": ["Cooling batch (soup)"]},
    "c": {"verdicts": [("Cooling batch (soup)", "DISCARD")],
          "counts": {"SAFE": 0, "ACTION": 0, "DISCARD": 1, "REHEAT-RESTART": 0, "UNKNOWN": 0},
          "flagged": ["Cooling batch (soup)"]},
    "d": {"verdicts": [("Walk-in fridge", "UNKNOWN")],
          "counts": {"SAFE": 0, "ACTION": 0, "DISCARD": 0, "REHEAT-RESTART": 0, "UNKNOWN": 1},
          "flagged": ["Walk-in fridge"]},
    "e": {"verdicts": [("Cold unit", "SAFE"), ("Hot unit", "SAFE"), ("Prep unit", "ACTION")],
          "counts": {"SAFE": 2, "ACTION": 1, "DISCARD": 0, "REHEAT-RESTART": 0, "UNKNOWN": 0},
          "flagged": ["Prep unit"]},
}

failures = []
for tid, payload in PAYLOADS.items():
    verdicts, counts, flagged = check(payload)
    exp = EXPECTED[tid]
    if verdicts != exp["verdicts"]:
        failures.append(f"{tid}: verdicts {verdicts} != expected {exp['verdicts']}")
    if counts != exp["counts"]:
        failures.append(f"{tid}: counts {counts} != expected {exp['counts']}")
    if flagged != exp["flagged"]:
        failures.append(f"{tid}: flagged {flagged} != expected {exp['flagged']}")
    with open(f"{OUTDIR}/test-{tid}.json", "w") as f:
        json.dump(payload, f, indent=1)
    print(f"test {tid}: verdicts={verdicts} counts={counts} flagged={flagged}")

if failures:
    print("FAILURES:")
    for x in failures:
        print(" -", x)
    raise SystemExit(1)
print("ALL 5 FIXTURES RECOMPUTED — exact match with food-safety-tests.json")
