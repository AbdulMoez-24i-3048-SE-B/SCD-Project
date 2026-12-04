const dims = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];
const scores = [3.5, 2, 3, 4, 3.5, 4.5];

export const goCard = {
  idea_id: 'idea_1',
  version: 1,
  title: 'Revision planner',
  text: 'Plans revision',
  evidence_index: { 'card_a#c0': { url: 'https://www.reddit.com/r/x/1', source: 'reddit', name: 'Revision pain', quote: 'q' } },
  objections: [{ dimension: 'competition', claim: 'PlannerX exists', accepted: true, evidence_ids: ['card_a#c0'] }],
  verdict: {
    verdict: 'GO', stability: 'BORDERLINE', score: 70.5, confidence: 0.74,
    gates: { evidence: 'pass', feasibility: 'pass', risk: 'pass', duplicate: 'pass' },
    gate_messages: [], missing: [],
    weights: { demand_pain: 15, competition: 15, differentiation: 15, feasibility: 25, risk: 10, learning: 20 },
    thresholds: { T_go: 70, T_no: 50, floor: 1.5 },
    scores: dims.map((d, i) => ({ dimension: d, score: scores[i], confidence: 0.8, evidence_ids: ['card_a#c0'], reason: `${d} reason` })),
    weakest_dimension: 'competition',
    what_would_make_go: [{ change: 'Raise competition from 2 to 3', dimension: 'competition', new_score: 73.5, new_verdict: 'GO', new_stability: 'STABLE' }],
    sensitivity: { runs: 14, flipped: 1, flips: ['feasibility weight -20% (25 to 20): score 69.9, PIVOT'] },
  },
};

export const thinCard = {
  ...goCard,
  objections: [],
  verdict: {
    ...goCard.verdict,
    verdict: 'INSUFFICIENT_EVIDENCE', stability: 'STABLE', score: null, confidence: 0,
    gates: { evidence: 'fail', feasibility: 'not_checked', risk: 'not_checked', duplicate: 'not_checked' },
    gate_messages: ['Evidence gate failed: 2 more independent source(s) (have 1, need 3)'],
    missing: ['2 more independent source(s) (have 1, need 3)'],
    what_would_make_go: [{ change: 'Collect evidence: 2 more independent source(s)', new_verdict: 're-run needed' }],
    sensitivity: { runs: 0, flipped: 0, flips: [] },
  },
};
