// Run the workflow's own deterministic Code JS offline in Node against all
// 5 fixtures (Validate -> Check Holding Temps -> Check Cooling Stages) and
// assert the expected verdicts and counts. The AI nodes are not run here —
// live tests cover them.
const fs = require('fs');
const path = require('path');

const STAGED = '/home/hatch/workspace/linkedin/staged/2026-12-05-food-safety-temp';
const wf = JSON.parse(fs.readFileSync(path.join(STAGED, 'foodsafety.json'), 'utf8'));

function jsOf(name) {
  const n = wf.nodes.find(x => x.name === name);
  if (!n) throw new Error('node not found: ' + name);
  return n.parameters.jsCode;
}

function run(js, input) {
  const fn = new Function('$json', '$', js);
  const out = fn(input, () => { throw new Error('$() not supported offline'); });
  return out[0].json;
}

const EXPECTED = {
  a: { verdicts: [['Walk-in fridge', 'SAFE'], ['Freezer', 'SAFE'], ['Hot well (soup)', 'SAFE'], ['Salad prep table', 'ACTION'], ['Cooling batch (chicken stock)', 'SAFE'], ['Cooked rice', 'DISCARD']], counts: { safe: 4, action: 1, discard: 1, reheat: 0, unknown: 0 }, flagged: ['Salad prep table', 'Cooked rice'] },
  b: { verdicts: [['Cooling batch (soup)', 'REHEAT-RESTART']], counts: { safe: 0, action: 0, discard: 0, reheat: 1, unknown: 0 }, flagged: ['Cooling batch (soup)'] },
  c: { verdicts: [['Cooling batch (soup)', 'DISCARD']], counts: { safe: 0, action: 0, discard: 1, reheat: 0, unknown: 0 }, flagged: ['Cooling batch (soup)'] },
  d: { verdicts: [['Walk-in fridge', 'UNKNOWN']], counts: { safe: 0, action: 0, discard: 0, reheat: 0, unknown: 1 }, flagged: ['Walk-in fridge'] },
  e: { verdicts: [['Cold unit', 'SAFE'], ['Hot unit', 'SAFE'], ['Prep unit', 'ACTION']], counts: { safe: 2, action: 1, discard: 0, reheat: 0, unknown: 0 }, flagged: ['Prep unit'] },
};

let failures = 0;
for (const tid of ['a', 'b', 'c', 'd', 'e']) {
  const payload = JSON.parse(fs.readFileSync(path.join(STAGED, 'tests', `test-${tid}.json`), 'utf8'));
  const v = run(jsOf('Validate Log'), { body: payload });
  const h = run(jsOf('Check Holding Temps'), v);
  const c = run(jsOf('Check Cooling Stages'), h);
  const exp = EXPECTED[tid];
  const gotVerdicts = c.verdicts.map(x => [x.unit, x.verdict]);
  const gotFlagged = c.flagged.map(x => x.unit);
  const ok = JSON.stringify(gotVerdicts) === JSON.stringify(exp.verdicts)
    && JSON.stringify(c.counts) === JSON.stringify(exp.counts)
    && JSON.stringify(gotFlagged) === JSON.stringify(exp.flagged)
    && c.hasFlagged === (exp.flagged.length > 0);
  console.log(`test ${tid}: verdicts=${JSON.stringify(gotVerdicts)} counts=${JSON.stringify(c.counts)} flagged=${JSON.stringify(gotFlagged)} ${ok ? 'OK' : 'MISMATCH'}`);
  if (!ok) { failures++; console.log('  expected:', JSON.stringify(exp)); }
}
if (failures) { console.error(`${failures} OFFLINE CHECK(S) FAILED`); process.exit(1); }
console.log('ALL 5 OFFLINE CHECKS PASS — workflow Code JS matches fixtures');
