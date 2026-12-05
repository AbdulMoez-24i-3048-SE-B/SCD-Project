# 001: The verdict is decided by plain code, not by a model

| | |
| --- | --- |
| Status | Accepted |
| Owner | Abdul Moez |
| Context | A verdict has to be explainable, repeatable and testable against the worked example in Description section 5.4. Language models gave different verdicts for the same scores on different runs, and a prompt change could silently move a threshold. |
| Options | (1) one model call returns scores and the verdict; (2) models return scores, a second model call decides; (3) models return scores with evidence ids, a deterministic engine (M11) applies the gates, weights, thresholds, confidence and sensitivity check. |
| Decision | Option 3. M11 is plain Python with the rules in `config/verdict.yaml`, mounted from a ConfigMap. Only M11 sets `verdict`; the orchestrator and critic only pass scores and objections in. |
| Why | Same input and config always give the same verdict, so every gate, threshold edge, sensitivity flip and what-if has a unit test, and the worked example (70.5 BORDERLINE, then 73.5 stable GO) is a test. Tuning changes a file, not a prompt, and every verdict records the rules version (`profile_weights`) it used. |
| Cost | Scores must arrive in a strict schema; a scorer that cannot cite evidence abstains and the result is INSUFFICIENT EVIDENCE instead of a guess. Some nuance a model might add is lost. |
| AI use | Drafted by AI (Claude); we checked the options against the Description and the engine tests. |
