# MoonScout — automatically loaded lunar prospecting

The Python files are the source of truth: edit `app.py`, `core.py`, and
`rasters.py` directly. `MoonScout.ipynb` is a smaller exploration and explanation
notebook that imports those modules; it does not generate application code.

The portfolio lives in `docs/index.html`. Run `python -m tools.verify_release` to reproduce
the implementation checks and refresh `docs/assets/verification.json`. The
[32-case hosted benchmark](evaluations/README.md) reports observed application
behavior separately. Independent helium-3 predictive accuracy has not been measured.

The app loads all its scientific data itself. There are no file uploaders, local-path fields, import screens, or configurable source URLs.

## Start here

For the application, read `app.py` → `core.py` → `rasters.py`. For a guided
explanation, open `MoonScout.ipynb`. For the final submission, start with the
[portfolio](https://e-yeh.github.io/Lunar_Prospector/).

| Location | Purpose |
| --- | --- |
| `app.py` | Streamlit map, chat, controls, and downloads. |
| `core.py` | Exposure, prospectivity, K-means, Gemini routing, and analysis. |
| `rasters.py` | Scientific source downloads, sampling, cache, and provenance. |
| `MoonScout.ipynb` | Exploration and explanation using the production functions. |
| `run.py` | Check Python syntax, run all tests, or launch Streamlit. |
| `tests/test_app.py` | Application, numerical, provider, and source-workflow tests. |
| `evaluations/` | Behavioral benchmark cases, protocol, observations, and evaluator. |
| `evaluations/results/` | Preserved hosted, fixture, and baseline result records. |
| `tools/` | Verification reporting and portfolio dataset/figure generation. |
| `docs/` | Portfolio, video, diagram, scientific snapshot, and verification report. |
| `requirements.txt` | One dependency list for the app, tools, and notebook. |

The [prepared dataset](docs/assets/methods/terrain-assignments.csv) and
[snapshot documentation](docs/assets/methods/snapshot.json) support reproduction
without downloading the original rasters. The notebook recomputes from the
source fields. The detailed scientific methods and configuration follow below.

## Run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

On Linux/Codespaces or macOS, create the environment with `python -m venv .venv`,
then use `.venv/bin/python -m pip install -r requirements.txt` and
`.venv/bin/python -m streamlit run app.py` instead of the Windows paths above.
The shared requirements include JupyterLab and Matplotlib for exploration and
portfolio generation; the Streamlit entry point remains `app.py`.

Open http://localhost:8501. First launch downloads about 1.2 GB into `.data/` beside the app. Allow several minutes and sufficient disk space. Later launches reuse cached source files and a sampled-data cache. The server needs outbound HTTPS access to the publisher endpoints. A failed load shows an error and retry button; it never substitutes generated data.

## Fixed sources

- LROC WAC TiO2: https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_TIO2
- USGS Kaguya MI OMAT: https://astrogeology.usgs.gov/search/map/kaguya_lunar_multiband_imager_mi_derived_optical_maturity_omat_50n50s_512ppd_59mpp

`rasters.py` downloads all eight WAC scientific PDS IMG abundance tiles from the LROC archive. The TIFFs under EXTRAS/BROWSE are 8-bit display products and are deliberately not used as wt% measurements. The IMG label identifies float32 TiO2 wt% values, about 400 m/pixel, and lunar projection metadata.

For OMAT the app downloads the publisher's 4 ppd scientific overview of the same 50N–50S product from the USGS Astrogeology distribution:
https://asc-pds-services.s3.us-west-2.amazonaws.com/mosaic/Lunar_MI_mineral_maps/index.html

This is real source data at lower resolution, not the 59 m/pixel full-resolution raster. The full-resolution product is 184320×51200 float pixels (about 38 GB uncompressed). The app labels the overview resolution in the interface and provenance. Credit JAXA/SELENE and Lemelin et al. (2016).

## Processing and provenance

A common 2-degree grid spans 180W–180E and 50S–50N. The app samples the nearest source pixel at grid centers, transforms coordinates using each raster's lunar CRS and handles longitude wrapping. It excludes missing or out-of-range samples (TiO2 0–15 wt%; OMAT 0–1). No missing measurement is fabricated or interpolated. This coarse overview cannot identify small local maxima or establish site suitability.

Atomic downloads include source URL, resolved URL, byte count and a locally calculated SHA-256 digest in `.data/`. The digest records downloaded content; it is not an independent publisher checksum. The sample cache is versioned. To refresh data, stop the server and remove `.data/` before restarting. Source URLs are fixed in code. Only successful complete downloads become cached files.

StandardScaler and KMeans use TiO2, OMAT, and modeled solar-wind exposure, k=6, n_init=10, seed 530. Terrain groups appear on Leafmap and in the candidate table. The only ranking method is the literature-based relative prospectivity index below. It does not measure helium-3 concentration. There are no slope, landing safety or economics layers.

## Literature-based prospectivity

Open **Map & shortlist** to inspect ranked candidates, or use **Ask MoonScout** to ask
for the best prospecting candidates. Both tabs share the same search state. For each eligible sample:

```text
P = TiO2_wt_percent * F / OMAT
F = geographic_exposure(latitude, longitude, shielded_fraction=0.25)
```

This uses the predictor in [Fa & Jin (2007), Equation 5](https://doi.org/10.1016/j.icarus.2007.03.014),
with their Equation 1 geographic flux model: a completely shielded quarter of the
orbit and normalization to the equatorial farside maximum. At the equatorial
central nearside, F = 1 - sin(pi/4); at the equatorial farside, F = 1.
The geometry is the same piecewise integral described below, evaluated at f=0.25.
No arbitrary additive weights or query-specific percentile normalization enter P.

**P is a relative prospectivity index, not ppb, a probability, or a 0–100 score.**
MoonScout does not apply the paper's Apollo-fitted concentration regression.
The use of newer WAC/Kaguya products is an experimental adaptation, not an
independently validated recalibration. Small positive OMAT can dominate the
ratio; uncertainty and a justified lower calibration boundary remain unresolved.
There is no arbitrary denominator floor, concentration extrapolation, or clipping
of large finite index values. No soil age, retention, saturation, local magnetic
shielding, or terrain correction is modeled.

### Input compatibility checked before implementation

| Input | Evidence and treatment |
| --- | --- |
| TiO2 | The [LROC scientific abundance product](https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_TIO2) supplies wt%, not a fraction or browse intensity: 8 means 8 wt%. Its values below 2 wt% are set to 1 wt%. P therefore requires 2–15 wt%; below-detection values are unavailable, not evidence of low prospectivity. |
| OMAT | The [Lemelin et al. (2016) product method](https://www.hou.usra.edu/meetings/lpsc2016/pdf/2994.pdf) uses Lucey's OMAT algorithm after correcting Kaguya reflectances toward Clementine. The downloaded raster is already OMAT; those reflectance corrections must not be applied again. Its scientific float32 band has scale 1 and offset 0. P requires finite 0 < OMAT <= 1; the upper limit is the existing prototype quality screen, not a proven regression calibration boundary. |
| Exposure F | Computed from the existing east-positive lunar coordinates, 0° at the sub-Earth meridian, with fixed global normalization. It is modeled relative exposure, not measured particle flux or accumulated dose. |
| Alignment | The existing paired 2-degree grid within 50 S–50 N is retained, using the publisher's 4 ppd OMAT overview. Products have different native resolutions; this does not reproduce the original study's Apollo sample calibration. |

The reviewed cached grid contains 8,997 paired samples: 7,512 have TiO2 below
detection; 17 have zero OMAT (all also below the TiO2 detection limit). There are
1,485 usable index values. Zero OMAT is explicitly rejected even if future data
pair it with detectable TiO2. Invalid values produce NaN plus a
`prospectivity_status`, never zero, infinity, or an imputed measurement. If more
than one exclusion applies, the status records the first reason (TiO2 before OMAT).
Filtering does not alter the underlying sample population or recompute index normalization.

### One exposure model and one ranking method

`prospectivity_index`, `solar_wind_exposure`, and `prospectivity_status` identify
the raw index, its modeled F input, and any exclusion reason. Map colors, candidate
explanations, exports, and terrain features now use the same f=0.25 exposure.
The previous percentile score, ranking selector, and adjustable-weight experiments
have been removed. Older ranking priorities fail validation rather than silently
switching objectives. Session policy version 11 clears stale fitted data and plans.

Let `lambda` be latitude, `a = abs(wrapped east longitude)`, both in radians,
and `f = 0.25`. Longitude zero is the sub-Earth meridian:

```text
G(a,f) = 2 + sin(a - pi*f) - sin(a + pi*f),  a <= pi*(0.5-f)
       = 1 + sin(a - pi*f),                 pi*(0.5-f) < a < pi*(0.5+f)
       = 2,                               a >= pi*(0.5+f)
F = cos(lambda) * G(a,f) / 2
```

F = 1 at the equatorial farside, approximately 0.292893 at the equatorial
central nearside, and 0.5 at 60° latitude on the farside. The geographic function
accepts other shielded fractions for numerical checks; the application fixes f=0.25.
The exposure assumption is modeled, not observed or fitted from these rasters.

The map defaults to the prospectivity layer, with unavailable index cells
transparent and LROC imagery at 25% opacity so the scientific overlay is visible.
Other surface layers are available for inspection; changing them never changes
the ranking. Numbered table rows match markers. CSV/JSON exports include full
precision, source provenance, the formula, and exposure assumptions.

### Feedback and layout

Feedback described the outputs and layout as confusing and suggested separate
map and chat tabs. The app now uses **Map & shortlist** and **Ask MoonScout**,
sharing region filters and candidates. A single ranking, explicit units, and
one exposure value make the outputs easier to distinguish. Automated tests verify
state sharing and tab behavior; a follow-up usability study is still needed.
The Codex development disclosure and detailed methods are retained in the portfolio. The app links directly to that section.

### Verification and release status

Application behavior is defined by `app.py`, `core.py`, and `rasters.py`.
The repository cleanup moves supporting tools and tests without changing these
three files. Implementation verification records their hashes alongside the
individual checks. Historical benchmark and dataset snapshot records remain
unchanged; their paths and hashes describe the versions used at the time.

```powershell
python run.py --check
python -m tools.verify_release
```

The verification record contains source hashes, individual checks, source receipts,
and input counts. Tests cover analytic values, orbital quadrature, bad inputs,
stable ties, validation of the sole ranking, clustering, mocked provider failures,
chat analyses, and the real-data Streamlit flow and exports. The mathematical
reference baseline is a correctness oracle, not another user-selectable score.
These 31 implementation checks include two source-workflow regressions.
The obsolete launcher and its compatibility test were removed together. These
checks are separate from the 32-case hosted benchmark and do not measure live-LLM or
geological accuracy. The historical hosted results have not been rerun for this
repository cleanup.

The reviewed grid has 1,485 usable index values. Its leading candidate is L04452
(1°N, 85°E), P=59.2076. Site IDs identify sampled grid centers, not deposits.
Independent helium-3 measurements are still needed before claiming predictive
accuracy; small-OMAT sensitivity and sparse sampling remain important limitations.

## Terrain clustering

K-means uses **TiO2, OMAT, and modeled solar-wind exposure** in every fit.
StandardScaler centers each input and scales it to unit variance. The existing
six groups (IDs 0–5), ten initializations, and random seed 530 are retained.
Coordinates influence clustering through exposure, not as additional inputs.

Equal scaling is a modeling choice, not a scientific reliability weighting.
Exposure can produce broad geographic divisions. Groups describe similarity in
these three inputs, not established terrain classes or helium-3 levels. Their
numeric labels and colors are arbitrary within the fit.

The portfolio’s **Methods** section preserves group counts, physical-unit means of all three inputs,
TiO2/OMAT and TiO2/exposure scatterplots using the same repeatable subset of up to
2,000 samples, and silhouette evaluated on up to 1,500 samples. The 2D projections
do not show the entire clustering space. Silhouette measures distance separation,
not geological accuracy or helium-3 predictive performance.

The fit runs once per session on all valid source samples. Query filters do not
refit groups. CSV exports include inputs and terrain labels; JSON includes the
feature list, scaler parameters, seed, group count, diagnostics, and exposure
assumptions. Terrain groups use the same f=0.25 exposure as the index; this can
change their labels relative to the prior exposure assumption. Group IDs never
enter the prospectivity formula.

Sample cache version 3 rebuilds older sampled tables from the nine required
source rasters, reusing valid cached downloads. This restores the TiO2/OMAT
validity mask rather than inheriting earlier filtering. The restored sample
population may change percentile ranks. Existing fitted session data resets
when this version loads. Missing raster measurements are never filled.

Full tests use publisher rasters and may download about 1.2 GB on a cold cache.
Exposure numerical tests and mocked planner checks can run independently:

```text
python -m unittest -v tests.test_app.GeographicExposureTests tests.test_app.GeminiPlannerTests
```

## Queries

Try `Find the top 5 prospecting candidates`, then `Compare candidates 1 and 3`. Region and TiO2 controls adjust the retrieved candidates. The app’s Downloads & provenance expander provides the current shortlist/query and full terrain assignments/settings, even when the shortlist is empty. Detailed methods and source receipts are also preserved in the portfolio.

All questions use the Gemini generateContent API with structured JSON output, followed by local plan validation. There is no Ollama service, engine toggle, or offline parser. The default model is `gemini-3.5-flash-lite`; configure `GEMINI_MODEL` server-side to use another Gemini structured-output-compatible model. The existing deterministic retrieval, K-means, ranking, and factual summary remain unchanged.

### Streamlit deployment configuration

In your published app's **Settings → Secrets**, save:

```toml
GEMINI_API_KEY = "your-key-here"
GEMINI_MODEL = "gemini-3.5-flash-lite"
```

Replace the old `OPENAI_API_KEY` setting with `GEMINI_API_KEY`; the app does not read or fall back to the old key. Use a Gemini Developer API key from Google AI Studio.

Locally, the same entries can go in `.streamlit/secrets.toml` (already ignored by Git), or environment variables. `core.py` contains an empty `GEMINI_API_KEY` default for configuration compatibility. Secrets take precedence over environment variables, then the code default. Never commit a real key in a notebook or Python file; use Streamlit secrets for the published app.

Edit the Python modules directly, run `python run.py --check` and the relevant tests, then commit the changed files. Streamlit Cloud continues using `app.py` as its entry point. No notebook export or Jupyter installation is needed for deployment. This integration uses the existing `requests` dependency, so no new package is required.

Gemini receives the submitted question, current settings, candidate rank/site IDs, terrain group IDs, previous settings, and pending clarification context. Raster arrays and prior generated answers are not sent as chat context. Missing credentials disable question submission; authentication, quota, network, refusal, incomplete-output, or validation failures retain previous results and show an error. Manual region controls remain available. API requests incur usage charges; public app visitors use the configured project's key. API protocol and failure handling are tested with mocked responses. The separately recorded hosted benchmark documents observed live behavior, failures, and incomplete captures; it is not rerun by the implementation tests.

References: [Gemini Structured Outputs](https://ai.google.dev/gemini-api/docs/structured-output), [Streamlit secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Checks

For failed Gemini HTTP requests, `core.py` writes a server-side warning
under the logger `moonscout.gemini`. After deploying `core.py`, reproduce the
error and look in Streamlit Cloud's app logs for
`Gemini request failed:`. The record contains `http_status`, `error_code`,
`error_type`, and `request_id`. Missing or suppressed identifiers appear as `null`.
Raw response bodies, provider messages, Authorization headers, API keys, and
question text are omitted. Identifier fields are length/character restricted
and rejected if they contain the supplied credential or a credential marker.
Public errors identify Gemini but never include raw provider messages. `tests/test_app.py` tests the logging safeguards.

```text
python -m unittest -v
```

Tests use the app-loaded real source cache for the normal path, and a simulated network exception for the failure path. No generated scientific data is used. Tests verify automatic population, query behavior, absence of upload controls, and no data fallback on source failure.

## Python source of truth

Edit the `.py` files directly. There is no export step or generated deployment
copy. This keeps code review, debugging, and tests aligned with the files that
Streamlit actually runs, and prevents a notebook export from overwriting fixes.

```powershell
python run.py --check
python run.py --test
python run.py --port 8503
```

`--check` compiles Python source text in memory without executing it or writing
source files. `--test` runs unittest discovery, including evaluator tests; full
tests can download publisher rasters if no compatible cache exists. The default
launcher opens Streamlit at http://127.0.0.1:8503. Direct
`python -m streamlit run app.py` remains supported (default port 8501).
`MoonScout_DATA_DIR` can point to an existing compatible cache; otherwise the
launcher uses `.data/` beside the app. Theme and application configuration stay
unchanged. Syntax checks are not a substitute for runtime tests.

Use `run.py` for checks, tests, and launching the app. The obsolete notebook
launcher has been removed. `python -m tools.verify_release` checks Python files
directly and writes the implementation evidence. Run tool commands with `-m`
from the repository root so imports and asset paths resolve consistently.
There is no notebook/module synchronization requirement.

### Smaller exploration notebook

```powershell
python -m pip install -r requirements.txt
python -m jupyterlab MoonScout.ipynb
```

Open the notebook from the repository root and use **Run All**. Its 18 cells
(9 code cells) import production functions to inspect the inputs, exposure model,
terrain groups, shortlist explanations, small-OMAT sensitivity, and historical
benchmark. It does not define a second implementation, launch Streamlit, or call
Gemini. The single `requirements.txt` includes the app, notebook, and plotting
dependencies; installing the project also installs Jupyter and Matplotlib.

The default walkthrough uses the bundled real sampled-data snapshot under
`docs/assets/methods/`, so it needs no API key or raster download. Set
`USE_PUBLISHER_RASTERS = True` only when you want to rebuild from the publisher
pipeline; a cold cache requires about 1.2 GB. Saved fitted columns are discarded
before recomputing with the production functions. The snapshot is a dated
reproduction input, not a replacement for the app's live source-loading pipeline.

Restart the notebook kernel and Run All after editing imported Python modules.
Clear outputs before committing to avoid stale results or sensitive content.
The former implementation notebook remains available in Git history. All nine
code cells were executed in order against the bundled snapshot during migration;
the Python source files remained unchanged.

## Chat analysis

In **Ask MoonScout**, try "Find the top 5 prospecting candidates", "Compare
candidates 1 and 3", "Explain why candidate 1 ranks first", "Explain terrain
groups", "Report coverage", or "Summarize this session". Search changes update
the shared map and shortlist. Candidate comparisons refer to its visible ranks.

Gemini selects an allowlisted action; Python validates its parameters and computes
the evidence. Ambiguous references prompt clarification without changing the map.
Unsupported measurements, ranking methods, formulas, or weight experiments are
intended to be rejected. The hosted benchmark records routing failures, including
a mixed supported/unsupported request that dropped the slope constraint. Exact
helium-3 concentration and landing safety remain outside the available evidence.

API keys stay server-side. Source failures show an explicit retry; provider errors
preserve the current results. Tests use mocked API responses rather than spending
credits or claiming to measure live Gemini behavior.


## LROC imagery overlay

The map displays the LROC WAC_GLOBAL 100 m/pixel source mosaic above the scientific
surface preview, with candidate markers above both. Tiles stream directly from
LROC's public WMS mirror (`https://wms1.im-ldi.com/`, `luna_wac_global`); imagery
availability depends on that service. Reduce **LROC imagery opacity** or disable
its entry in the map layer menu to reveal the scientific preview. The map uses a
longitude/latitude EPSG:4326 display grid supported by the service; Earth distance
tools remain disabled. Zooms beyond tile level 8 enlarge the existing tiles rather
than implying finer source detail. Imagery does not alter clustering, rankings,
coverage calculations, or the 2-degree scientific sampling grid.

Source: https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_GLOBAL


The map initially fits the full survey footprint (west -180, east 180, south -50,
north 50), including after resizing/fullscreen. Reducing the search bounds draws
an orange dashed rectangle above the rasters and filters candidates, while both
raster layers retain their full footprint. LROC tiles are explicitly clipped at
the footprint boundary, including tiles that straddle +/-50 degrees. Scientific
color scales use the full survey samples so changing search bounds does not
recolor the surrounding map. Manual map zoom and pan remain available.

## Benchmark v2

The adapted 32-case / 35-turn benchmark covers prospectivity search, analysis,
conversation, limits, and red-team requests. Hosted results: 22 verified passes,
5 failures, 2 provider errors, and 3 cases with incomplete intermediate-state
capture. Offline fixtures passed 32/32; the always-search comparator passed 1/32.
These are separate measurements, not helium-3 prediction accuracy.

See [the evaluation protocol and failure cases](evaluations/README.md),
[recorded hosted grades](evaluations/results/hosted-v2.json), and the portfolio evidence
section. Application behavior was not changed in this benchmark update.


## Portfolio methods snapshot

The app now opens directly into Map & shortlist / Ask MoonScout. Its former
Methods & project page is consolidated into `docs/index.html#methods`, with
scientific assumptions, complete input rules, source credits, development
disclosure, clustering plots, and profile/diagnostic downloads. The app retains
concise interpretation help, Gemini processing disclosure, a portfolio link, and
session-specific downloads. Ranking and routing logic are unchanged.

Rebuild the static portfolio snapshot with:

```powershell
python -m pip install -r requirements.txt
python run.py --check
python -m tools.export_methods
```

This exports all sampled assignments, physical-unit group means, the fixed plot
subset, two SVG figures, and `docs/assets/methods/snapshot.json` with diagnostics,
source receipts, library versions, and hashes. Charts use the same 2,000-sample
subset; silhouette uses the fit’s separate fixed subset of up to 1,500 rows.
These measure cluster structure, not helium-3 predictive accuracy. Commit the
snapshot assets and the generated HTML together. Matplotlib is used for
documentation and exploration, and is included in the shared requirements file. No Gemini requests are made by the snapshot exporter.
