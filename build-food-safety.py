#!/usr/bin/env python3
"""Build the AI Food Safety Temperature Checker workflow JSON (n8n 2.47.7).

Pattern source: build-waitlist-filler.py (same stack, live-tested 5/5).
Design: FOODSAFETYPREVIEW.md for 2026-12-05 — a restaurant POSTs its daily
temperature log (JSON): unit, type, temp in degF, hours already spent in the
danger zone, cooling start readings for cooling batches. Code checks every
reading deterministically against FDA Food Code thresholds — cold holding
41F or below = SAFE; hot holding 135F or above = SAFE; freezer 0F or
below = SAFE; anything 41-135F is in the danger zone and its cumulative
clock counts. Over 4 hours in the zone = DISCARD (reheating does NOT reset
the clock). Cooling is two-stage: 135->70F within 2 hours, then 70->41F
within 4 more hours (6 total). Miss stage 1 -> reheat to 165F and restart
the clock, or discard; miss the 6-hour total -> DISCARD, no reheat
exception. A blank temp or missing unit = excluded + UNKNOWN flag, never
guessed. AI writes ONLY the corrective-action brief for flagged units — it
never invents a temp, a time, or a reading, and nothing is auto-discarded
or auto-served; the manager decides. Output: daily food-safety report —
SAFE / ACTION / DISCARD / REHEAT-RESTART / UNKNOWN per unit, with the
exact rule cited for each verdict, plus the AI brief for flagged units.
No Gmail/Sheets nodes (VM egress proxy blocks them). No Form Trigger.
Verdicts are deterministic Code, NEVER AI arithmetic.
"""
import json
import uuid

STAGED = "/home/hatch/workspace/linkedin/staged/2026-12-05-food-safety-temp"
OUT = STAGED + "/foodsafety.json"
WEBHOOK_ID = 'a1b2c3d4-5e6f-4a7b-8c9d-0e1f2a3b4c5d'
WORKFLOW_ID = 'F00dS4fetyChk12'


def uid():
    return str(uuid.uuid4())


VALIDATE_JS = r"""const body = $json.body || $json;
const business = body.business || 'Spice House restaurant';
const log_date = body.log_date || null;
const readings = Array.isArray(body.readings) ? body.readings : [];
if (!log_date) {
  throw new Error('Invalid log: log_date is required');
}
if (!readings.length) {
  throw new Error('Invalid log: readings must be a non-empty array');
}
return [{json: {business, log_date, readings}}];"""

CHECK_HOLDING_JS = r"""const d = $json;
function num(v) { if (v === null || v === undefined || v === '') return null; const n = Number(v); return isFinite(n) ? n : null; }
function verdictFor(r, idx) {
  const unit = String(r.unit || 'Unknown unit');
  const type = String(r.type || '').toLowerCase().trim();
  const temp = num(r.temp_f);
  const hours = num(r.hours_in_zone);
  const h = hours === null ? 0 : hours;
  if (type !== 'cooling' && temp === null) {
    return {idx, unit, type: type || 'unknown', temp_f: null, hours_in_zone: hours, verdict: 'UNKNOWN', rule: 'No reading — excluded from the SAFE count, manual check required, never guessed', action: 'Check the unit and sensor by hand before service.'};
  }
  if (type === 'cold') {
    if (temp <= 41) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'SAFE', rule: 'FDA Food Code 3-501.16(A)(2) — cold holding at 41°F or below', action: null};
    if (temp <= 135) {
      if (h > 4) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'DISCARD', rule: 'FDA Food Code 3-501.19 — over 4 hours in the danger zone (41–135°F); reheating does not reset the clock', action: 'Discard the food now.'};
      return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'FDA Food Code 3-501.19 — in the danger zone (41–135°F), under 4 hours so still saveable', action: 'Chill now and re-check in 30 minutes.'};
    }
    return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'Reading above the danger zone for a cold unit — verify the unit and sensor', action: 'Verify the sensor and the unit before service.'};
  }
  if (type === 'hot') {
    if (temp >= 135) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'SAFE', rule: 'FDA Food Code 3-501.16(A)(1) — hot holding at 135°F or above', action: null};
    if (temp > 41) {
      if (h > 4) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'DISCARD', rule: 'FDA Food Code 3-501.19 — over 4 hours in the danger zone (41–135°F); reheating does not reset the clock', action: 'Discard the food now.'};
      return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'FDA Food Code 3-501.19 — in the danger zone (41–135°F), under 4 hours so still saveable', action: 'Reheat to 165°F and re-check, or chill now.'};
    }
    return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'Below 135°F hot holding — food is cooling into the danger zone', action: 'Reheat to 165°F and re-check before service.'};
  }
  if (type === 'freezer') {
    if (temp <= 0) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'SAFE', rule: 'Freezer at 0°F or below', action: null};
    if (temp <= 41) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'Freezer above 0°F — frozen food is at risk', action: 'Check the freezer unit now; move stock if it keeps rising.'};
    if (h > 4) return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'DISCARD', rule: 'FDA Food Code 3-501.19 — over 4 hours in the danger zone (41–135°F); reheating does not reset the clock', action: 'Discard the food now.'};
    return {idx, unit, type, temp_f: temp, hours_in_zone: h, verdict: 'ACTION', rule: 'FDA Food Code 3-501.19 — in the danger zone (41–135°F), under 4 hours so still saveable', action: 'Chill now and re-check in 30 minutes.'};
  }
  return {idx, unit, type: type || 'unknown', temp_f: temp, hours_in_zone: h, verdict: 'UNKNOWN', rule: 'Unit type not recognised — cannot check against the Food Code', action: 'Check the unit by hand before service.'};
}
const verdicts = [];
const cooling = [];
for (let i = 0; i < d.readings.length; i++) {
  const r = d.readings[i];
  if (String(r.type || '').toLowerCase().trim() === 'cooling') {
    const c = Object.assign({}, r);
    c._idx = i;
    cooling.push(c);
  } else verdicts.push(verdictFor(r, i));
}
return [{json: {business: d.business, log_date: d.log_date, verdicts, cooling}}];"""

CHECK_COOLING_JS = r"""const d = $json;
function num(v) { if (v === null || v === undefined || v === '') return null; const n = Number(v); return isFinite(n) ? n : null; }
const verdicts = d.verdicts.slice();
for (const r of d.cooling) {
  const unit = String(r.unit || 'Unknown unit');
  const idx = (r._idx === undefined || r._idx === null) ? verdicts.length : r._idx;
  const s1h = num(r.stage1_hours);
  const s1f = num(r.stage1_to_f);
  const th = num(r.total_hours);
  const tf = num(r.total_to_f);
  if (s1h === null || s1f === null || th === null || tf === null) {
    verdicts.push({idx, unit, type: 'cooling', stage1_hours: s1h, stage1_to_f: s1f, total_hours: th, total_to_f: tf, verdict: 'UNKNOWN', rule: 'Cooling readings incomplete — excluded from the SAFE count, manual check required, never guessed', action: 'Check the batch by hand before service.'});
    continue;
  }
  if (s1f > 70 && s1h >= 2) {
    verdicts.push({idx, unit, type: 'cooling', stage1_hours: s1h, stage1_to_f: s1f, total_hours: th, total_to_f: tf, verdict: 'REHEAT-RESTART', rule: 'FDA Food Code 3-501.14 — missed 70°F within 2 hours of cooling', action: 'Reheat to 165°F and restart the cooling clock, or discard.'});
  } else if (tf > 41 && th >= 6) {
    verdicts.push({idx, unit, type: 'cooling', stage1_hours: s1h, stage1_to_f: s1f, total_hours: th, total_to_f: tf, verdict: 'DISCARD', rule: 'FDA Food Code 3-501.14 — missed 41°F within 6 hours total; no reheat exception', action: 'Discard the batch now.'});
  } else if (tf <= 41 && th <= 6) {
    verdicts.push({idx, unit, type: 'cooling', stage1_hours: s1h, stage1_to_f: s1f, total_hours: th, total_to_f: tf, verdict: 'SAFE', rule: 'FDA Food Code 3-501.14 — cooled 135→70°F within 2 hours, then to 41°F within 6 hours total', action: null});
  } else {
    verdicts.push({idx, unit, type: 'cooling', stage1_hours: s1h, stage1_to_f: s1f, total_hours: th, total_to_f: tf, verdict: 'ACTION', rule: 'FDA Food Code 3-501.14 — still cooling; the 6-hour clock is running', action: 'Keep cooling and re-check at the 6-hour mark.'});
  }
}
// Restore the log's original reading order (cooling verdicts were checked last).
verdicts.sort((a, b) => a.idx - b.idx);
for (const v of verdicts) delete v.idx;
const counts = {safe: 0, action: 0, discard: 0, reheat: 0, unknown: 0};
for (const v of verdicts) {
  if (v.verdict === 'SAFE') counts.safe++;
  else if (v.verdict === 'ACTION') counts.action++;
  else if (v.verdict === 'DISCARD') counts.discard++;
  else if (v.verdict === 'REHEAT-RESTART') counts.reheat++;
  else counts.unknown++;
}
const flagged = verdicts.filter(v => v.verdict !== 'SAFE');
const flaggedSummary = flagged.map(v => v.unit + ' — ' + v.verdict + ': ' + v.rule + ' Action: ' + v.action).join(' | ');
const hasFlagged = flagged.length > 0;
return [{json: {business: d.business, log_date: d.log_date, verdicts, counts, flagged, flaggedSummary, hasFlagged}}];"""

PARSE_BRIEF_JS = r"""// The AI Agent outputs {output: '<text>'} — recover the brief via the checked item.
const base = $('Check Cooling Stages').first().json;
const raw = $json.output;
let brief = '';
if (typeof raw === 'string') brief = raw.trim();
else if (raw && typeof raw === 'object') brief = (raw.brief || raw.text || '').toString().trim();
if (!brief) {
  brief = 'Flagged units need action before service: ' + base.flagged.map(v => v.unit + ' (' + v.verdict + ') — ' + v.action).join('; ');
}
const summary = base.counts.safe + ' SAFE, ' + base.counts.action + ' ACTION, ' + base.counts.discard + ' DISCARD, ' + base.counts.reheat + ' REHEAT-RESTART, ' + base.counts.unknown + ' UNKNOWN out of ' + base.verdicts.length + ' units checked.';
return {json: Object.assign({}, base, {brief, summary})};"""

CLEAN_BRIEF_JS = r"""const d = $json;
const summary = d.counts.safe + ' SAFE, 0 flagged out of ' + d.verdicts.length + ' units checked — every unit is within its FDA Food Code limit.';
return {json: Object.assign({}, d, {brief: 'No flagged units — every reading is within its FDA Food Code limit. Nothing to fix before service.', summary})};"""

BUILD_REPORT_JS = r"""// Report data comes from the Merge node (Parse Brief or Clean Brief).
const d = $('Merge').first().json;
function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;'); }
function readingCell(v) {
  if (v.type === 'cooling') return '135→' + v.stage1_to_f + '°F in ' + v.stage1_hours + 'h, then ' + v.total_to_f + '°F in ' + v.total_hours + 'h total';
  if (v.temp_f === null || v.temp_f === undefined) return 'no reading';
  let s = v.temp_f + '°F';
  if (v.hours_in_zone) s += ' (' + v.hours_in_zone + 'h in zone)';
  return s;
}
const rows = d.verdicts.map(v => '<tr><td>' + esc(v.unit) + '</td><td>' + esc(v.type) + '</td><td>' + esc(readingCell(v)) + '</td><td><b>' + v.verdict + '</b></td><td>' + esc(v.rule) + '</td><td>' + esc(v.action || '—') + '</td></tr>').join('');
const html = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Food Safety Report</title><style>body{font-family:Arial,sans-serif;margin:32px;color:#222}table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:8px;text-align:left}th{background:#f2f2f2}pre{background:#f7f7f7;padding:16px;white-space:pre-wrap}</style></head><body><h1>Daily Food Safety Report — ' + esc(d.business) + '</h1><p>Log date: <b>' + esc(d.log_date) + '</b> · ' + esc(d.summary) + '</p><h2>Units checked</h2><table><tr><th>Unit</th><th>Type</th><th>Reading</th><th>Verdict</th><th>Rule (FDA Food Code)</th><th>Action</th></tr>' + rows + '</table><h2>Corrective-action brief (manager decides — nothing is auto-discarded or auto-served)</h2><pre>' + esc(d.brief) + '</pre><p>Thresholds: cold holding 41°F or below; hot holding 135°F or above; freezer 0°F or below; danger zone 41–135°F; over 4 hours in the zone = discard (reheating does not reset the clock); cooling 135→70°F within 2 hours, then to 41°F within 6 hours total. Blank readings are reported, never filled in. This report catches out-of-range temperatures and missed cooling clocks before service — it does not claim to prevent food poisoning.</p></body></html>';
return [{json: {html, business: d.business, log_date: d.log_date, verdicts: d.verdicts, counts: d.counts, flagged: d.flagged, brief: d.brief, summary: d.summary}}];"""


def code_node(name, js, pos, mode=None):
    params = {"jsCode": js}
    if mode:
        params["mode"] = mode
    return {
        "id": uid(), "name": name, "type": "n8n-nodes-base.code",
        "typeVersion": 2, "position": pos, "parameters": params,
    }


def agent_node(name, text_expr, system_msg, pos):
    return {
        "id": uid(), "name": name, "type": "@n8n/n8n-nodes-langchain.agent",
        "typeVersion": 3.1, "position": pos,
        "parameters": {
            "promptType": "define",
            "text": text_expr,
            "options": {"systemMessage": system_msg},
        },
    }


# NOTE: the prompt asks for PLAIN TEXT only (no JSON) so no literal '}}'
# can ever appear inside the prompt string — n8n's expression parser ends
# the expression at the first '}}'.
BRIEF_TEXT = """={{ '<context>You are the kitchen-safety assistant for a restaurant. A deterministic checker has already tested every temperature reading against the FDA Food Code — your only job is to write the short corrective-action brief for the flagged units. Nothing is auto-discarded or auto-served; the manager decides.</context>' + '<task>Write the corrective-action brief, plain text only, no JSON, no markdown.</task>' + '<input>Business: ' + $json.business + '. Log date: ' + $json.log_date + '. Flagged units: ' + $json.flaggedSummary + '.</input>' + '<rules>Cover ONLY the flagged units exactly as given — never change a temperature, a time, or a verdict, and never invent a reading. For each flagged unit give one line: what to do now and by when. Keep it under 120 words, plain and direct. Never claim the food is safe to serve when a unit is flagged DISCARD or UNKNOWN.</rules>' }}"""

nodes = [
    {
        "id": uid(), "name": "README Note", "type": "n8n-nodes-base.stickyNote",
        "typeVersion": 1, "position": [0, 0],
        "parameters": {
            "color": 4,
            "content": "## AI Food Safety Temperature Checker (demo restaurant, Spice House)\nThe restaurant POSTs its daily temperature log (JSON): unit, type (cold / hot / freezer / cooling), temp in °F, hours already in the danger zone, cooling-stage readings. Code checks every reading deterministically against the FDA Food Code — cold 41°F or below SAFE, hot 135°F or above SAFE, freezer 0°F or below SAFE; danger zone 41–135°F, over 4 hours = DISCARD (reheating does not reset the clock); cooling 135→70°F within 2h, then to 41°F within 6h total — miss stage 1 = reheat to 165°F and restart, miss 6h total = DISCARD. Blank temp or missing unit = excluded + UNKNOWN, never guessed. AI writes ONLY the corrective-action brief for flagged units — nothing is auto-discarded or auto-served, the manager decides. Output: daily safety report SAFE / ACTION / DISCARD / REHEAT-RESTART / UNKNOWN per unit, with the exact rule cited for each verdict. No email/sheet step (no Google APIs on this VM).",
            "height": 300, "width": 460,
        },
    },
    {
        "id": uid(), "name": "Daily Log Webhook", "type": "n8n-nodes-base.webhook",
        "typeVersion": 2, "position": [0, 320],
        "notes": "POST the daily temperature log here (JSON): {business: 'Spice House restaurant', log_date: '2026-12-05', readings: [{unit: 'Walk-in fridge', type: 'cold', temp_f: 38}, {unit: 'Freezer', type: 'freezer', temp_f: -2}, {unit: 'Hot well (soup)', type: 'hot', temp_f: 142}, {unit: 'Salad prep table', type: 'cold', temp_f: 47, hours_in_zone: 2.5}, {unit: 'Cooling batch (chicken stock)', type: 'cooling', stage1_hours: 1.75, stage1_to_f: 70, total_hours: 5.5, total_to_f: 41}, {unit: 'Cooked rice', type: 'hot', temp_f: 118, hours_in_zone: 4.5}]}.",
        "parameters": {"httpMethod": "POST", "options": {}, "path": "foodsafety", "responseMode": "responseNode"},
        "webhookId": WEBHOOK_ID,
    },
    code_node("Validate Log", VALIDATE_JS, [260, 320]),
    code_node("Check Holding Temps", CHECK_HOLDING_JS, [520, 320]),
    code_node("Check Cooling Stages", CHECK_COOLING_JS, [780, 320]),
    {
        "id": uid(), "name": "Route: Has Flagged?", "type": "n8n-nodes-base.if",
        "typeVersion": 2.2, "position": [1040, 320],
        "parameters": {
            "conditions": {
                "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
                "conditions": [{
                    "id": uid(),
                    "leftValue": "={{ $json.hasFlagged }}",
                    "rightValue": True,
                    "operator": {"type": "boolean", "operation": "equals"},
                }],
                "combinator": "and",
            },
            "looseTypeValidation": False, "options": {},
        },
    },
    agent_node("Draft Corrective Actions", BRIEF_TEXT,
               "You are the kitchen-safety assistant for a restaurant. Return ONLY the corrective-action brief text — no JSON, no markdown, no extra commentary.",
               [1300, 160]),
    code_node("Parse Brief", PARSE_BRIEF_JS, [1560, 160], mode="runOnceForEachItem"),
    code_node("Clean Brief", CLEAN_BRIEF_JS, [1300, 480], mode="runOnceForEachItem"),
    {
        "id": uid(), "name": "Merge", "type": "n8n-nodes-base.merge",
        "typeVersion": 3, "position": [1820, 320],
        "parameters": {"mode": "append", "numberInputs": 2, "options": {}},
    },
    {
        "id": uid(), "name": "Groq Chat Model", "type": "@n8n/n8n-nodes-langchain.lmChatGroq",
        "typeVersion": 1, "position": [2080, 160],
        "parameters": {"model": "openai/gpt-oss-120b", "options": {"temperature": 0.3, "maxTokensToSample": 8000}},
        "credentials": {"groqApi": {"id": "7JX1ltl0qs1xrSEY", "name": "Groq account"}},
    },
    code_node("Build Safety Report", BUILD_REPORT_JS, [2080, 320]),
    {
        "id": uid(), "name": "Respond — Safety Report", "type": "n8n-nodes-base.respondToWebhook",
        "typeVersion": 1.1, "position": [2340, 320],
        "parameters": {
            "respondWith": "text",
            "responseBody": "={{ JSON.stringify($json) }}",
            "options": {"responseHeaders": {"entries": [{"name": "Content-Type", "value": "application/json; charset=utf-8"}]}},
        },
    },
]

connections = {
    "Daily Log Webhook": {"main": [[{"index": 0, "node": "Validate Log", "type": "main"}]]},
    "Validate Log": {"main": [[{"index": 0, "node": "Check Holding Temps", "type": "main"}]]},
    "Check Holding Temps": {"main": [[{"index": 0, "node": "Check Cooling Stages", "type": "main"}]]},
    "Check Cooling Stages": {"main": [[{"index": 0, "node": "Route: Has Flagged?", "type": "main"}]]},
    "Route: Has Flagged?": {"main": [
        [{"index": 0, "node": "Draft Corrective Actions", "type": "main"}],
        [{"index": 0, "node": "Clean Brief", "type": "main"}],
    ]},
    "Draft Corrective Actions": {"main": [[{"index": 0, "node": "Parse Brief", "type": "main"}]]},
    "Parse Brief": {"main": [[{"index": 0, "node": "Merge", "type": "main"}]]},
    "Clean Brief": {"main": [[{"index": 1, "node": "Merge", "type": "main"}]]},
    "Merge": {"main": [[{"index": 0, "node": "Build Safety Report", "type": "main"}]]},
    "Build Safety Report": {"main": [[{"index": 0, "node": "Respond — Safety Report", "type": "main"}]]},
    "Groq Chat Model": {"ai_languageModel": [[
        {"index": 0, "node": "Draft Corrective Actions", "type": "ai_languageModel"},
    ]]},
}

wf = {
    "id": WORKFLOW_ID,
    "active": False,
    "connections": connections,
    "name": "AI Food Safety Temperature Checker",
    "nodes": nodes,
    "pinData": {},
    "settings": {"executionOrder": "v1"},
}

with open(OUT, "w") as f:
    json.dump(wf, f, indent=1)

print("wrote", OUT, "nodes:", len(nodes), "webhookId:", WEBHOOK_ID, "workflowId:", WORKFLOW_ID)
