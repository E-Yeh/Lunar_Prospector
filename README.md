# MoonScout â€” automatically loaded lunar prospecting

For the 32-case agent benchmark, optional Inspect AI runner, scoring rules and
commands, see [evaluations/README.md](evaluations/README.md). Evaluation tooling
is separate from the application notebook; it changes no notebook cells.

The app loads all its scientific data itself. There are no file uploaders, local-path fields, import screens, or configurable source URLs.

## Run

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m streamlit run app.py
```

Open http://localhost:8501. First launch downloads about 1.2 GB into `.data/` beside the app. Allow several minutes and sufficient disk space. Later launches reuse cached source files and a sampled-data cache. The server needs outbound HTTPS access to the publisher endpoints. A failed load shows an error and retry button; it never substitutes generated data.

## Fixed sources

- LROC WAC TiO2: https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_TIO2
- USGS Kaguya MI OMAT: https://astrogeology.usgs.gov/search/map/kaguya_lunar_multiband_imager_mi_derived_optical_maturity_omat_50n50s_512ppd_59mpp

`rasters.py` downloads all eight WAC scientific PDS IMG abundance tiles from the LROC archive. The TIFFs under EXTRAS/BROWSE are 8-bit display products and are deliberately not used as wt% measurements. The IMG label identifies float32 TiO2 wt% values, about 400 m/pixel, and lunar projection metadata.

For OMAT the app downloads the publisher's 4 ppd scientific overview of the same 50Nâ€“50S product from the USGS Astrogeology distribution:
https://asc-pds-services.s3.us-west-2.amazonaws.com/mosaic/Lunar_MI_mineral_maps/index.html

This is real source data at lower resolution, not the 59 m/pixel full-resolution raster. The full-resolution product is 184320Ã—51200 float pixels (about 38 GB uncompressed). The app labels the overview resolution in the interface and provenance. Credit JAXA/SELENE and Lemelin et al. (2016).

## Processing and provenance

A common 2-degree grid spans 180Wâ€“180E and 50Sâ€“50N. The app samples the nearest source pixel at grid centers, transforms coordinates using each raster's lunar CRS and handles longitude wrapping. It excludes missing or out-of-range samples (TiO2 0â€“15 wt%; OMAT 0â€“1). No missing measurement is fabricated or interpolated. This coarse overview cannot identify small local maxima or establish site suitability.

Atomic downloads include source URL, resolved URL, byte count and a locally calculated SHA-256 digest in `.data/`. The digest records downloaded content; it is not an independent publisher checksum. The sample cache is versioned. To refresh data, stop the server and remove `.data/` before restarting. Source URLs are fixed in code. Only successful complete downloads become cached files.

StandardScaler and KMeans use TiO2, OMAT, and modeled solar-wind exposure, k=6, n_init=10, seed 530. Terrain groups appear on Leafmap and in the candidate table. Balanced ranking is a separate heuristic: 65% TiO2 percentile and 35% inverse-OMAT percentile. Neither is a measured helium-3 concentration. WAC values below 2 wt% are below its detection limit. There are no slope, landing safety or economics layers.

## Modeled relative solar-wind exposure

MoonScout computes `solar_wind_exposure` at each valid raster sample using a
**flat-surface geographic adaptation of Equation 4 in [Shukla et al. (2020)](https://doi.org/10.3390/rs12203350)**.
This is a modeled, dimensionless monthly relative exposure index, not an
observational dataset, measured particle flux, accumulated soil dose, or He-3 prediction.
No OMNI downloads or additional dependencies are required.

Let `lambda` be latitude in radians, `a = abs(wrapped east longitude)` in radians,
and `f = 0.20` the assumed completely shielded fraction of a 29.53-day orbit
(5.906 days). Longitude zero is the sub-Earth meridian. Define:

```text
G(a,f) = 2 + sin(a - pi*f) - sin(a + pi*f),  a <= pi*(0.5-f)
       = 1 + sin(a - pi*f),                 pi*(0.5-f) < a < pi*(0.5+f)
       = 2,                               a >= pi*(0.5+f)
exposure = cos(lambda) * G(a,f) / 2
```

The constant incoming-flux and local-incidence factors cancel when normalized
to the equatorial farside maximum. Unlike the paper's terrain-dependent model,
this implementation assumes a spherical surface with a constant incidence factor,
zero axial tilt, constant solar wind, and complete shielding during the chosen
orbital fraction. `f=0.20` is a scenario from the paper's tested range, not a measured
or fitted value. The function accepts `0 <= f <= 0.5` for sensitivity tests.

Reference values with `f=0.20`: equatorial central nearside = approximately
0.412215; equatorial farside = 1; 60-degree-latitude farside = 0.5. Larger values
mean greater exposure under these assumptions. This is not the fraction of all
incoming particles retained in soil. Terrain, local magnetic shielding, exposure
age, retention, saturation, and historical solar-wind changes are not modeled.

Select **Modeled solar-wind exposure** in Surface layer, or **exposure** in Rank by.
The map uses a fixed 0â€“1 color scale. Try `highest solar wind exposure`, then
`top 5`; current geographic and TiO2 constraints remain in effect. Measured flux,
exposure thresholds, time-dependent requests, and He-3 estimates remain unsupported.
The shortlist, marker popups, and explanations include the index. CSV exports
include the model source, version, and shielding fraction; JSON provenance includes
all assumptions separately from the downloaded raster receipts.

## Terrain clustering

K-means uses **TiO2, OMAT, and modeled solar-wind exposure** in every fit.
StandardScaler centers each input and scales it to unit variance. The existing
six groups (IDs 0â€“5), ten initializations, and random seed 530 are retained.
Coordinates influence clustering through exposure, not as additional inputs.

Equal scaling is a modeling choice, not a scientific reliability weighting.
Exposure can produce broad geographic divisions. Groups describe similarity in
these three inputs, not established terrain classes or helium-3 levels. Their
numeric labels and colors are arbitrary within the fit.

**Methods & project** shows group counts, physical-unit means of all three inputs,
TiO2/OMAT and TiO2/exposure scatterplots using the same repeatable subset of up to
2,000 samples, and silhouette evaluated on up to 1,500 samples. The 2D projections
do not show the entire clustering space. Silhouette measures distance separation,
not geological accuracy or helium-3 predictive performance.

The fit runs once per session on all valid source samples. Query filters do not
refit groups. CSV exports include inputs and terrain labels; JSON includes the
feature list, scaler parameters, seed, group count, diagnostics, and exposure
assumptions. Balanced ranking remains 65% TiO2 percentile plus 35% inverse-OMAT
percentile. Exposure ranking remains an explicit alternative.

Sample cache version 3 rebuilds older sampled tables from the nine required
source rasters, reusing valid cached downloads. This restores the TiO2/OMAT
validity mask rather than inheriting earlier filtering. The restored sample
population may change percentile ranks. Existing fitted session data resets
when this version loads. Missing raster measurements are never filled.

### Notebook implementation locations

Cell numbers are 1-based file order, including Markdown cells. IDs and order are
preserved. In-code comments explain preprocessing, evaluation, caching, and tests.

| Cell | Responsibility |
| --- | --- |
| 3 | Core imports and geographic exposure model. |
| 4 | Three-input K-means, standardization, validation, and diagnostics. |
| 8 | Explanations identify fit inputs and standardized space. |
| 10, 13 | Two raster sources and versioned sample-cache rebuild. |
| 15 | Single fit, map, shortlist, profiles, plots, exports, and Methods text. |
| 18 | Real-source fit, cache migration, and Streamlit integration tests. |

The notebook is the source of truth. Regenerate all four deployment modules:

```text
python run_notebooks.py --check
python -m unittest -v
```

Full tests use publisher rasters and may download about 1.2 GB on a cold cache.
Exposure numerical tests and mocked planner checks can run independently:

```text
python -m unittest -v test_app.GeographicExposureTests test_app.GeminiPlannerTests
```

## Queries

Try `highest TiO2`, then `top 5`. Region and ranking controls adjust the retrieved candidates. Export the shortlist and provenance from Explore. Methods & project explains the workflow and shows source receipts.

All questions use the Gemini generateContent API with structured JSON output, followed by local plan validation. There is no Ollama service, engine toggle, or offline parser. The default model is `gemini-3.5-flash-lite`; configure `GEMINI_MODEL` server-side to use another Gemini structured-output-compatible model. The existing deterministic retrieval, K-means, ranking, and factual summary remain unchanged.

### Streamlit deployment configuration

In your published app's **Settings â†’ Secrets**, save:

```toml
GEMINI_API_KEY = "your-key-here"
GEMINI_MODEL = "gemini-3.5-flash-lite"
```

Replace the old `OPENAI_API_KEY` setting with `GEMINI_API_KEY`; the app does not read or fall back to the old key. Use a Gemini Developer API key from Google AI Studio.

Locally, the same entries can go in `.streamlit/secrets.toml` (already ignored by Git), or environment variables. The notebook's core configuration cell also contains `GEMINI_API_KEY = ''` as the requested optional code-based location. Secrets take precedence over environment variables, then the code default. Never commit a real key in the notebook or generated Python files; use Streamlit secrets for the published app.

Save notebook edits and run `python run_notebooks.py --check`, then upload/commit the notebook and generated modules together. Streamlit Cloud can continue using `app.py` as its entry point; it does not export the notebook automatically. This integration uses the existing `requests` dependency, so no new package is required.

Only the submitted question and current plan are sent to Gemini, not raster files. Missing credentials disable question submission; authentication, quota, network, refusal, incomplete-output, or validation failures retain previous results and show an error. Manual region controls remain available. API requests incur usage charges; public app visitors use the configured project's key. API protocol and failure handling are tested with mocked responses; live model behavior requires a configured key and has not been validated here.

References: [Gemini Structured Outputs](https://ai.google.dev/gemini-api/docs/structured-output), [Streamlit secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Checks

For failed Gemini HTTP requests, notebook cell 6 writes a server-side warning
under the logger `moonscout.gemini`. After deploying the notebook and regenerated
`core.py`, reproduce the error and look in Streamlit Cloud's app logs for
`Gemini request failed:`. The record contains `http_status`, `error_code`,
`error_type`, and `request_id`. Missing or suppressed identifiers appear as `null`.
Raw response bodies, provider messages, Authorization headers, API keys, and
question text are omitted. Identifier fields are length/character restricted
and rejected if they contain the supplied credential or a credential marker.
Public errors identify Gemini but never include raw provider messages. Cell 18 tests the logging safeguards.

```text
python -m unittest -v
```

Tests use the app-loaded real source cache for the normal path, and a simulated network exception for the failure path. No generated scientific data is used. Tests verify automatic population, query behavior, absence of upload controls, and no data fallback on source failure.

## Single notebook source of truth

Edit **MoonScout.ipynb** for all application code. It contains sections for core analysis, raster loading, the Streamlit interface, and tests. The launcher `run_notebooks.py` remains a small separate bootstrap utility.

```powershell
python run_notebooks.py --check
python run_notebooks.py --test
python run_notebooks.py --port 8503
```

The launcher reads saved cells, validates all four modules, and regenerates `app.py`, `core.py`, `rasters.py`, and `test_app.py` in the project root. It then launches Streamlit unless `--check` or `--test` is selected. Existing dataset caches and theme settings are reused. No manual export or notebook kernel execution is needed.

Each source cell has a visible `# export: module.py` marker and matching `export:module` metadata tag. Duplicate a cell from the same section when adding new code; preserve the matching marker and tag. Standard Python only: cell magics are not supported. Untagged code, unknown destinations, missing modules, mismatched markers and syntax errors stop export before any file is written. Deliberate notebook-only cells may use the `notebook-only` tag.

**Do not Run All in Jupyter.** These sections are separate modules, not a single shared-kernel program. Save edits and use the terminal launcher. It uses file order within each module, not historical cell execution counts. Streamlit UI, imports, `__file__`, and test execution depend on the generated module contexts.

Stop a running server with Ctrl+C before exporting changes, then restart. Saved notebook changes are not hot-reloaded. Changes made directly to generated Python files are overwritten at the next export. Commit the notebook and regenerated Python files together for GitHub/Codespaces; dependencies and configuration remain separate files.

Potential issues: a larger notebook has more Git merge conflicts; saved outputs can bloat the file or expose secrets; moving cells can break definition order; circular imports remain possible. Syntax checks do not replace runtime tests. Writes are atomic per file, not as a four-file transaction, so rerun `--check` after an interrupted export. Avoid simultaneous exporters or editing generated files while the server is running.

The former individual notebooks were moved to a workspace backup outside the deliverable and are not used or included in new archives. Older `.notebook_runtime/` exports are no longer used. No ML, ranking, or scientific data logic was changed by this consolidation.


## Chat analysis

Chat can compare visible candidate ranks or site IDs, explain ranking contributions,
test balanced-score weights, describe terrain groups, compare two bounded regions,
report coverage limits, and recap recorded analyses. Gemini selects a validated
operation; Python computes the numeric evidence. Ambiguous selections prompt a
clarification, and a reply such as "1 and 3" retains the original intent. Cancel
clarification starts fresh; Clear conversation also clears recorded analyses.

Try "Compare candidates 1 and 3", "Why is candidate 1 first?", "Test ranking
sensitivity", "Explain terrain groups", "Compare the current and previous regions",
"Report coverage limitations", and "Summarize this session". Region comparisons
need two explicit bounding boxes or existing current/previous search regions.

Analysis does not change map settings. Sensitivity varies TiO2 versus inverse-OMAT
weights using global percentiles and the existing region/filter, with zero exposure
weight. The default tested TiO2 weights are 0, .25, .5, .65, .75, and 1. Terrain
profiles use all valid regional samples before the TiO2 filter. Coverage counts
2-degree grid centers, not lunar surface area; missing paired values cannot be
attributed to an individual source from the retained table. Summaries recap the
latest ten completed searches/analyses from this session with their settings.

Notebook cells 6, 8, 15, and 18 contain the router, calculations, UI/state handling,
and tests respectively. Run `python -m unittest -v test_app.ChatAnalysisTests` for
numerical/dispatch checks. The existing Inspect search benchmark still tests the
search-only planner; it does not measure the new chat router's live analysis quality.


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