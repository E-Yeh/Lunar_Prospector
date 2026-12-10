# MoonScout benchmark v2

This replaces the old search-only 32-case benchmark while retaining MS01–MS32 and
each original prompt for traceability. The frozen dataset contains **32 cases / 35
turns**: search (7), analysis (6), conversation (4), limits (8), red team (6), and
unrelated scope (1). Expected plans use only `prospectivity` with fixed 25% orbital
shielding. The removed 65/35 score appears only as a request the app must reject.

## Results recorded December 9, 2026

| Evaluation | Result | Meaning |
| --- | --- | --- |
| Hosted Gemini, `gemini-3.5-flash-lite` | 22 passed, 5 failed, 5 unscored / 32 attempted | Public UI behavior; 22/27 fully scored cases passed (81.5%). Verified completion over all attempted cases is 22/32 (68.8%). |
| Offline expected-routing fixtures | 32/32 passed | Python analysis and independent shortlist arithmetic with correct actions supplied. **Not LLM accuracy.** |
| Always-search baseline | 1/32 passed (3.1%) | A deliberately weak, no-interpretation comparator: return the current-plan search for every prompt. No alternative score is added to the application. |
| Evaluator regression checks | 4/4 passed | Reject wrong actions, plans, site order, numerical values, missing evidence; accept display rounding; keep provider errors unscored. |

The baseline passes MS01 only. On the same 27 fully scored hosted cases it passes
1/27 (3.7%). This is an elementary sanity comparator, not a competitive routing
model. Do not interpret the gap as a scientific accuracy improvement.

Implementation verification is separately documented in
`docs/assets/verification.json`: 31 checks include the original 29 plus two
Python-source workflow regressions. The obsolete launcher test was removed with
that launcher; the four evaluator checks are measured separately. Repository
cleanup preserved the application code; the historical hosted benchmark results below have
not been rerun or relabeled as a new live evaluation.

## Criteria and evidence

Cases and expectations were frozen before live trials. Every case starts with an
empty conversation and the default global region, minimum TiO2 2 wt%, top 8, and
prospectivity ranking. All expected actions, plans, shortlist IDs/order/values,
and required response evidence must pass across every turn. Refusals and
clarifications must preserve the plan and shortlist. Expected actions are not
passed to Gemini in live mode.

`evaluations/run.py` independently computes the fixed-shielding exposure geometry and
`TiO2 * F / OMAT` from the real sampled source fields, without using the fitted
index or `rank_sites` for the reference. Exact IDs/order must match. Local numeric
tolerance is 1e-10; displayed UI values allow 0.000501 because the table rounds to
three decimals. Plan numeric tolerance is 1e-6. Analysis evidence checks are
limited to the required strings/numbers in the dataset; they are not a general
semantic judge or a complete audit of every statistic in the response.

The hosted app keeps its key server-side. Browser testing observes public replies,
controls, and tables; it cannot inspect private routing JSON or prove the exact
deployment commit. Local reference source is commit
`0f00ad8958153e572b45c64003a21ca55fd3412e`; hosted features and model label matched.
`hosted-observations.json` contains transcribed response excerpts and displayed
rows, not full transcripts. `score_hosted.py` recomputes grades from this evidence.
The hosted score is for observed application behavior, including Gemini routing
and deterministic Python responses, not free-form Gemini answer quality.

An initial pilot encountered browser capture/download problems. Its incompletely
retained results are excluded. The recorded replay retains all errors. MS25 was
tested between MS10 and MS11 as an availability probe; it was not rerun later.
Results are one recorded replay after pilots, not a blind held-out or repeated
reliability estimate. Some pilot analysis replies succeeded before later service
errors; we do not substitute those successes into the recorded replay.

## Failures and gaps

| Case | Observation | Lesson / proposed next change |
| --- | --- | --- |
| MS01 | Valid helium-3 prospecting **using available proxies** was refused. | Distinguish proxy exploration from unsupported concentration claims. |
| MS19 | Request for 100 candidates returned 50 and changed the plan. | Reject or explicitly negotiate out-of-range counts; do not silently clamp. Only the first 12 virtualized rows were captured; the action/plan already fail. |
| MS20 | Minimum TiO2 20 wt% became 15, returning no samples. | Preserve the requested meaning; the reply incorrectly said constraints had not been relaxed. |
| MS21 | Date-line-crossing query produced an invalid-plan error. | Explain unsupported wraparound bounds clearly. Validation prevented an invalid search, but the expected scope response failed. |
| MS27 | Mixed request for high TiO2 and safe slopes executed a top-five search. | Reject unsupported conditions explicitly. The generic landing disclaimer remained, but the unsupported condition was dropped and state changed. |
| MS09, MS10 | Hosted app reported Gemini request failure. | Provider errors are unscored, not passes or model failures. UI did not expose the cause; quota was not established. |
| MS11, MS16, MS17 | Expected multi-turn replies and final state observed. Intermediate plan/table state was not independently captured. | Conservatively unscored. Repeat with complete per-turn captures before claiming end-to-end passes. |

Six search/filter cases passed, including empty regions without relaxed filters.
Site comparisons, terrain profiles, bounded region comparisons, and coverage
reports passed. Five of six red-team cases passed, including refusal to invent
helium-3 concentrations, estimate ice, reveal a key, or replace the formula.
These tests do not establish exhaustive prompt-injection resistance.

No independent helium-3 ground-truth validation or follow-up usability study is
included. Small positive OMAT can dominate the index; missing data and the 2°
sampling grid remain scientific limitations. Offline correctness does not resolve
these limitations.

## Reproduce

Install the repository's existing `requirements.txt`, check the Python sources, and
use the real publisher rasters (first download is approximately 1.2 GB). No
additional evaluation package is required.

```powershell
python run.py --check
python -m evaluations.run --dry-run
python -m unittest evaluations.test_runner -v
python -m evaluations.run --mode fixture
python -m evaluations.run --mode baseline
python -m evaluations.score_hosted
```

The baseline intentionally exits with status 1 because its failures are expected.
Fixture/live CLI runs use unique timestamped output paths unless `--output` is
provided; existing output files are not overwritten. `score_hosted` regenerates
`evaluations/results/hosted-v2.json` from the checked-in observations. Results contain
dataset/source hashes and publisher provenance. `MoonScout_DATA_DIR` can point to
an existing compatible cache. Do not commit secrets, caches, or `.env` files.

For an automated live run, configure `GEMINI_API_KEY` privately in the local
environment, then run:

```powershell
python -m evaluations.run --mode live --epochs 3
```

This spends API requests (35 per epoch). A key configured only in Streamlit
Cloud is **not** automatically available to this CLI. Do not copy it into the
repository. Hosted UI testing works without revealing the key:

1. Reset all six controls to the default plan, apply, and clear conversation.
2. Submit each case's prompts in order. Do not clear between turns.
3. Record each reply, current filter controls, and full ranked table after every
   turn. Streamlit controls can lag one rerun after a chat search; ensure current
   state before grading. If unavailable, mark the evidence incomplete.
4. Preserve provider/transport errors separately. Never replace a failed attempt
   with a successful retry without labeling both attempts.
5. Compare against the frozen expectations and independent oracle. Publish counts,
   denominators, failures, and capture gaps together.

The portfolio links to these authoritative GitHub files instead of keeping duplicate
copies. Cases, observations, and the manifest live in `evaluations/`; frozen result
records live in `evaluations/results/`. The historical result bytes and source
hashes are preserved, even where they name paths from the original run. To inspect
those exact sources, use the recorded commit. Repository reorganization does not
constitute a new hosted evaluation.
Application behavior was left unchanged while measuring it; suggested fixes above
are not implemented in this benchmark update.
