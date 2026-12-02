# DDR-001: Decide verdicts with deterministic code, not a model

| | |
|---|---|
| **Title** | Decide GO / PIVOT / NO-GO / INSUFFICIENT EVIDENCE with a deterministic engine (M11) |
| **Status** | Accepted |
| **Context** | A verdict must be explainable, reproducible and testable at every threshold (Description 5.3: gates, weighted score, confidence, challenge, sensitivity, what-would-make-GO). Model outputs vary between calls and cannot be unit-tested on exact edges such as 69.99 vs 70.00. |
| **Options** | (1) an LLM reads the six scores and writes the verdict; (2) an LLM decides, code checks the result afterwards; (3) plain code with every rule in a ConfigMap, and models only produce the scores that feed it. |
| **Decision** | Option 3. `services/verdict` is pure Python with no model calls. Rules (presets, T_go 70, T_no 50, floor 1.5, confidence formula, gate limits, challenge penalties, sensitivity steps) live in `config/verdict.yaml`, mounted as the `verdict-config` ConfigMap. Models score dimensions; the engine decides. |
| **Why** | Same input, byte-identical output (sorted JSON, 2-decimal rounding only in the output), proven by a random-input property test. The worked example reproduces exactly: 70.5 GO, BORDERLINE under a 20% feasibility weight change (69.9), stable GO after Competition 2 to 3 (73.5 / 73.07). 93 tests and 98% coverage, including every edge (69.99/70/70.01, 49.99/50, floor 1.49/1.5, confidence 0.499/0.5). Tests found a real bug a model would have hidden: rounding inputs before the threshold check turned 3.4995 into 3.5 and a PIVOT into a GO. |
| **Cost** | Rules are only as good as their numbers, so changing them means a new `engine_version`/`weights_version` and a new evaluation run. Nuance a model might add has to come in through the scores and the Skeptic/critic challenge instead of the verdict step. |
| **AI use** | Engine and tests drafted with an AI assistant; every rule was checked line by line against Description 5.3, and the worked example was verified by hand. |
