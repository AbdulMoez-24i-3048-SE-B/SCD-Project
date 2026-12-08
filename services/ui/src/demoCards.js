// Sample verdict cards for the home page. They are made up and only feed the
// Figure 4 diagram so each kind of outcome can be replayed.
const DIMS = ['demand_pain', 'competition', 'differentiation', 'feasibility', 'risk', 'learning'];
const WEIGHTS = { demand_pain: 15, competition: 15, differentiation: 15, feasibility: 25, risk: 10, learning: 20 };
const T = { T_go: 70, T_no: 50, floor: 1.5 };
const RULES = { min_sources: 3, min_platforms: 2, min_confidence: 0.5, differentiation_override: 3, weight_shift: 0.2, score_shift: 0.5 };

// Same formulas as the verdict engine, so the working shown for a sample adds up
const weighted = (scores) => Math.round(DIMS.reduce((a, d, i) => a + WEIGHTS[d] * scores[i], 0) / 5 * 10) / 10;
const confidence = (nSources) => Math.round((0.7 * 0.75 + 0.3 * Math.min(1, nSources / 5)) * 100) / 100;

function card(over, scores, gates = {}) {
  const nSources = gates.n_sources ?? 6;
  return {
    idea_id: 'sample', version: 1, title: 'Sample idea', text: '', evidence_index: {}, objections: [], deep_searched: false,
    available_hours: 240,
    gate_inputs: { n_sources: 6, n_platforms: 3, estimated_hours: 160, risk_blockers: [], duplicate_product: null, ...gates },
    ...over.card,
    verdict: {
      verdict: 'GO', stability: 'STABLE', score: weighted(scores), confidence: confidence(nSources),
      gates: { evidence: 'pass', feasibility: 'pass', risk: 'pass', duplicate: 'pass' },
      gate_messages: [], missing: [], weights: WEIGHTS, thresholds: T, rules: RULES,
      scores: DIMS.map((d, i) => ({ dimension: d, score: scores[i], confidence: 0.75, evidence_ids: scores[i] === null ? [] : ['sample#c0'], reason: '' })),
      weakest_dimension: 'competition', what_would_make_go: [], sensitivity: { runs: 14, flipped: 0, flips: [] },
      ...over.verdict,
    },
  };
}

export const SAMPLES = [
  { key: 'go', label: 'GO', card: card({}, [4, 3.5, 3.5, 4, 4, 4.5]) },
  {
    key: 'borderline', label: 'GO, borderline',
    card: card({ verdict: { stability: 'BORDERLINE', sensitivity: { runs: 14, flipped: 1, flips: ['feasibility weight -20% (25 to 20): score 69.9, PIVOT'] } } }, [3.5, 2, 3, 4, 3.5, 4.5]),
  },
  { key: 'pivot', label: 'PIVOT', card: card({ verdict: { verdict: 'PIVOT', weakest_dimension: 'differentiation' } }, [3.5, 2.5, 1.5, 3.5, 3, 4]) },
  {
    key: 'nogo', label: 'NO-GO, too big',
    card: card({ verdict: { verdict: 'NO-GO', score: null, confidence: 0, gates: { evidence: 'pass', feasibility: 'fail', risk: 'not_checked', duplicate: 'not_checked' } } }, [3, 2, 2.5, 1, 3, 3], { estimated_hours: 900 }),
  },
  {
    key: 'thin', label: 'Insufficient evidence',
    card: card({ card: { deep_searched: true }, verdict: { verdict: 'INSUFFICIENT_EVIDENCE', score: null, confidence: 0, gates: { evidence: 'fail', feasibility: 'not_checked', risk: 'not_checked', duplicate: 'not_checked' } } },
      [null, null, null, null, null, null], { n_sources: 1, n_platforms: 1 }),
  },
];

// What happens to each sample, in plain words, for the home page
export function sampleStory(key, card) {
  const v = card.verdict;
  const g = card.gate_inputs;
  const stories = {
    go: `It passes all four gates and every dimension is scored. The weighted score is ${v.score}, at least 70, with nothing below the floor, and the sensitivity check never flips it: a stable GO.`,
    borderline: `It passes the gates and scores ${v.score}, just over 70. Moving the feasibility weight down 20% drops the score below 70, so it is a GO marked borderline.`,
    pivot: `The gates pass, but the score of ${v.score} is between 50 and 70. The verdict is PIVOT, naming differentiation as the weakest dimension to work on.`,
    nogo: `It needs about ${g.estimated_hours} hours and the student has ${card.available_hours}. The feasibility gate stops it as NO-GO before any score is added up.`,
    thin: `Only ${g.n_sources} source on ${g.n_platforms} platform. Deep search runs once, the evidence is still too thin, and the engine says INSUFFICIENT EVIDENCE instead of guessing.`,
  };
  return stories[key];
}
