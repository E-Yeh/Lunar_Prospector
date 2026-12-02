# GENERATED FROM MoonScout.ipynb. Edit the notebook, not this file.
# MoonScout.ipynb cell 3
# export: core.py

# Import JSON/regex helpers, numerical tables, HTTP requests, and scikit-learn tools
# Used for deterministic analysis and Gemini query planning.
import json
import os
import numpy as np
import pandas as pd
import requests
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.metrics import silhouette_score

# DEFAULT defines the initial search region in degrees, minimum TiO2 in wt%,
# maximum shortlist size, and ranking priority. Callers copy it before editing.
# Start with the full supported survey footprint: all longitudes, 50 S to 50 N.
DEFAULT = dict(west=-180., east=180., south=-50., north=50., minimum_tio2=2., top_n=8, priority='balanced')

# Gemini configuration: an environment variable can select another model that
# supports Gemini structured JSON outputs. The app also reads Streamlit secrets.
GEMINI_MODEL = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite')

# Optional code-based key location requested by the project owner. Leave empty
# for a published repository and configure GEMINI_API_KEY in Streamlit secrets.
GEMINI_API_KEY = ''

# A strict envelope lets the model explicitly decline unsupported requests.
# Every plan field is required; validate_plan still enforces numeric/business rules.
PLAN_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'properties': {
        'supported': {'type': 'boolean'},
        'plan': {
            'type': 'object', 'additionalProperties': False,
            'properties': {
                **{key: {'type': 'number'} for key in
                   ['west', 'east', 'south', 'north', 'minimum_tio2']},
                'top_n': {'type': 'integer'},
                'priority': {'type': 'string', 'enum': ['balanced', 'tio2', 'maturity', 'exposure']},
            },
            'required': list(DEFAULT),
        },
    },
    'required': ['supported', 'plan'],
}

# Geographic exposure model configuration. f=0.20 is a scenario assumption
# (5.906 days per 29.53-day orbit), not a fitted or observed shielding fraction.
EXPOSURE_SHIELDED_FRACTION = 0.20
EXPOSURE_MODEL = {
    'name': 'Flat-surface normalized geographic solar-wind exposure',
    'version': '1.0',
    'source': 'https://doi.org/10.3390/rs12203350',
    'equation': '4, flat-surface simplification; divided by equatorial farside value',
    'shielded_fraction': EXPOSURE_SHIELDED_FRACTION,
    'synodic_month_days': 29.53,
    'units': 'dimensionless, 0 to 1',
    'longitude_convention': 'degrees east; 0=sub-Earth meridian, +/-180=farside',
    'assumptions': ['constant incident solar wind', 'complete shielding during fraction f',
                    'spherical Moon; zero axial tilt; constant local incidence factor'],
    'excludes': ['OMNI or other measured particle data', 'terrain and local magnetic shielding',
                 'soil exposure age, retention and saturation', 'helium-3 concentration'],
}


def geographic_exposure(latitude, longitude, shielded_fraction=EXPOSURE_SHIELDED_FRACTION):
    """Return relative monthly exposure (0..1), not flux or He-3 abundance.

    Adapted from Shukla et al. (2020), Eq. 4. A constant surface-incidence
    factor and F0 cancel on normalization by the equatorial farside maximum.
    Scalars and broadcast-compatible arrays are accepted; angles are degrees.
    """
    # Bound the physical domain before evaluating the three longitude regimes.
    if (isinstance(shielded_fraction, (bool, np.bool_)) or
            not np.isscalar(shielded_fraction)):
        raise ValueError('Shielded fraction must be a finite number from 0 to 0.5.')
    f = float(shielded_fraction)
    if not np.isfinite(f) or not 0 <= f <= 0.5:
        raise ValueError('Shielded fraction must be a finite number from 0 to 0.5.')
    lat, lon = np.broadcast_arrays(np.asarray(latitude, dtype=float),
                                  np.asarray(longitude, dtype=float))
    if not np.all(np.isfinite(lat)) or not np.all(np.isfinite(lon)) or np.any(np.abs(lat) > 90):
        raise ValueError('Coordinates must be finite and latitude must be within +/-90 degrees.')
    # Wrap either east-longitude convention to [-180,180); east/west exposure
    # is symmetric in this idealized model. This also joins the dateline cleanly.
    phi = np.deg2rad(np.abs((lon + 180.) % 360. - 180.))
    edge_near, edge_far = np.pi * (0.5 - f), np.pi * (0.5 + f)
    # Integrate the sunward projected area outside the completely shielded arc:
    # central nearside, transition toward the limbs, then unaffected farside.
    longitude_factor = np.where(
        phi <= edge_near,
        2. + np.sin(phi - f*np.pi) - np.sin(phi + f*np.pi),
        np.where(phi < edge_far, 1. + np.sin(phi - f*np.pi), 2.))
    # Division by 2 fixes a global reference, independent of the selected region.
    # Clip roundoff only; the mathematical model already lies between zero and one.
    return np.clip(np.cos(np.deg2rad(lat)) * longitude_factor / 2., 0., 1.)

# MoonScout.ipynb cell 4
# export: core.py

# All three inputs contribute to terrain similarity after standardization.
# Exposure is modeled from geography, not measured particle flux.
TERRAIN_FEATURES = ['tio2', 'omat', 'solar_wind_exposure']
TERRAIN_GROUPS = 6
TERRAIN_FEATURE_LABEL = 'TiO2 + OMAT + exposure'


def sampled_silhouette(x, labels, indices):
    """Measure hard-label separation on shared rows, or None if undefined."""
    # A repeatable subset bounds evaluation cost. The fit may assign
    # only one group in this subset, or one group per row; silhouette then has no
    # mathematical definition. Report unavailable rather than inventing a zero.
    sampled_labels = np.asarray(labels)[indices]
    if not 1 < len(np.unique(sampled_labels)) < len(indices):
        return None
    return float(silhouette_score(x[indices], sampled_labels))


def fit_terrain(df, k=TERRAIN_GROUPS):
    """Fit K-means to three standardized inputs; return rows and silhouette."""
    df = df.copy().reset_index(drop=True)
    # Recompute exposure so imported values cannot replace the documented model.
    # Coordinates influence clustering through exposure, not as extra inputs.
    df['solar_wind_exposure'] = geographic_exposure(df.latitude, df.longitude)
    feature_names = list(TERRAIN_FEATURES)
    df['terrain_features'] = TERRAIN_FEATURE_LABEL
    df['clustering_space'] = 'Standardized features'
    if isinstance(k, bool) or not isinstance(k, (int, np.integer)) or k < 2:
        raise ValueError('Clustering requires an integer group count of at least 2.')
    features = df[feature_names].to_numpy(dtype=float)
    if not np.isfinite(features).all():
        raise ValueError('Terrain features must contain only finite values.')
    if len(df) <= k or len(df[feature_names].drop_duplicates()) < k:
        raise ValueError(f'Need more than {k} rows and at least {k} distinct feature vectors.')

    # Center and scale all three inputs so physical units do not determine
    # Euclidean distances. Equal scaling is a modeling choice, not a statement
    # that the measured proxies and modeled exposure are equally reliable.
    scaler = StandardScaler().fit(features)
    x = scaler.transform(features)
    km = KMeans(n_clusters=k, random_state=530, n_init=10).fit(x)
    df['kmeans_cluster'] = km.labels_.astype(str)
    df['cluster'] = df['kmeans_cluster']
    df['terrain_model'] = 'K-means'
    df['site_id'] = [f'L{i:05d}' for i in range(len(df))]
    # Grouping describes similarity. Ranking remains the independent 65/35
    # heuristic; exposure affects terrain labels but does not enter this score.
    df['score'] = 100*(.65*df.tio2.rank(pct=True)+.35*(-df.omat).rank(pct=True))

    # A fixed subset makes evaluation reproducible and limits its memory cost.
    # Silhouette describes distance separation, not geological accuracy.
    indices = np.random.RandomState(530).permutation(len(df))[:min(1500,len(df))]
    km_sil = sampled_silhouette(x, km.labels_, indices)
    df.attrs['terrain_diagnostics'] = dict(
        features=feature_names, clustering_dimensions=int(x.shape[1]),
        exposure_model=dict(EXPOSURE_MODEL), groups=int(k), seed=530, n_init=10,
        samples=len(df), silhouette_samples=len(indices),
        scaler_mean=scaler.mean_.tolist(), scaler_scale=scaler.scale_.tolist(),
        kmeans_silhouette=km_sil)
    return df, km_sil



# MoonScout.ipynb cell 5
# export: core.py

# validate_plan(plan) checks the complete query schema and returns the same plan
# on success; invalid fields, bounds, counts, or priorities raise ValueError.
def validate_plan(plan):
    if set(plan) != set(DEFAULT):
        raise ValueError('The query plan has unexpected or missing fields.')
    
    # Reject booleans, nonnumeric values, NaN, and infinity in numeric fields.
    for key in ['west','east','south','north','minimum_tio2','top_n']:
        if isinstance(plan[key], bool) or not isinstance(plan[key], (float,int)) or not np.isfinite(plan[key]):
            raise ValueError(f'Invalid numeric value for {key}.')
    
    # Restrict every plan (including agent requests) to the supported map footprint.
    # A single region must remain ordered and cannot cross the date line.
    if not -180<=plan['west']<plan['east']<=180 or not -50<=plan['south']<plan['north']<=50:
        raise ValueError('Use ordered lunar bounds: -180 <= west < east <= 180 and -50 <= south < north <= 50. Split dateline-crossing regions.')
    
    # Constrain the TiO2 threshold and require a whole-number shortlist size.
    if not 0<=plan['minimum_tio2']<=15 or not 1<=plan['top_n']<=50 or int(plan['top_n'])!=plan['top_n']:
        raise ValueError('TiO2 must be 0–15 wt%; candidate count must be an integer from 1–50.')
    if plan['priority'] not in ['balanced','tio2','maturity','exposure']:
        raise ValueError('Unsupported ranking priority.')
    return plan

# MoonScout.ipynb cell 6
# export: core.py

# Use a dedicated server logger. Only the small, sanitized diagnostic record
# below is emitted; never pass a Response, exception, request, or headers to it.
import logging
import re


def log_gemini_failure(response, api_key):
    """Log status and safe identifiers without exposing credentials or raw bodies."""
    def safe_identifier(value):
        """Keep bounded identifier tokens; discard credential-like or unsafe text."""
        # Provider fields are untrusted. Reject an entire field if it contains
        # the key we sent, common credential markers, whitespace, or punctuation
        # outside this narrow identifier alphabet. Do not log partial key values.
        if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', value):
            return None
        if (api_key and api_key.casefold() in value.casefold()) or 'sk-' in value.casefold() or 'aiza' in value.casefold():
            return None
        return value

    # Some gateways return HTML or malformed JSON. Diagnostic parsing must not
    # replace the original HTTP error, and parsing exceptions must never be logged.
    try:
        payload = response.json()
    except (ValueError, TypeError, AttributeError):
        payload = {}
    error = payload.get('error', {}) if isinstance(payload, dict) else {}
    if not isinstance(error, dict):
        error = {}
    headers = getattr(response, 'headers', {})
    request_id = headers.get('x-request-id') if hasattr(headers, 'get') else None
    status = getattr(response, 'status_code', None)
    diagnostic = {
        'http_status': status if type(status) is int and 100 <= status <= 599 else None,
        # Google uses a numeric HTTP-style code and a symbolic status.
        'error_code': error.get('code') if type(error.get('code')) is int
                      and 100 <= error['code'] <= 599 else safe_identifier(error.get('code')),
        'error_type': safe_identifier(error.get('status')),
        'request_id': safe_identifier(request_id),
    }
    # Never include error.message: authentication messages can repeat a key.
    # Likewise omit Authorization, other headers, URL parameters, question text,
    # model output, and traceback details. Null fields mean absent or suppressed.
    logging.getLogger('moonscout.gemini').warning(
        'Gemini request failed: %s', json.dumps(diagnostic, sort_keys=True))


# plan_query sends a question and current constraints to Gemini and returns a
# validated plan. It never sends raster files, executes model code, or uses an
# offline parser. Failed requests leave state management to the calling UI.
def plan_query(query, current, api_key=None, model=GEMINI_MODEL):
    if not query.strip():
        raise ValueError('Enter a prospecting question.')
    validate_plan(current)
    key = (api_key or os.getenv('GEMINI_API_KEY') or GEMINI_API_KEY).strip()
    if not key:
        raise ValueError('Configure GEMINI_API_KEY in Streamlit secrets or the server environment.')
    system = (
        'Translate lunar prospecting requests into the supplied JSON schema. '
        'Preserve current plan values unless the user changes them. '
        'Bounds are degrees east [-180,180] and north [-50,50]; minimum_tio2 is wt%. '
        'Requests outside these bounds are unsupported: set supported=false and retain the current plan. '
        'top_n must be 1-50. priority is balanced, tio2, maturity, or exposure. '
        'Lower OMAT means greater optical maturity. Best spots means balanced proxy ranking. '
        'Only geographic bounds, TiO2 thresholds, candidate count, and these ranking priorities are supported. '
        'Requests for highest solar-wind exposure use priority=exposure: this is a modeled relative '
        'geographic exposure index, not measured flux or accumulated dose. '
        'Exposure thresholds and changes to shielding assumptions are unsupported. '
        'For requests requiring helium abundance, measured solar wind, time-dependent flux, slope, landing safety, other elements, '
        'mining feasibility, or any unavailable constraint, set supported=false and return the current plan unchanged. '
        'Never silently drop an unsupported constraint or invent measurements. '
        'For supported requests set supported=true. Current plan: ' + json.dumps(current)
    )
    # Use Google's native REST API without adding an SDK to the Streamlit app.
    # Send the key only in a server-side header, never in the URL or diagnostics.
    # Restrict the model to a bare ID so configuration cannot alter the endpoint.
    if not re.fullmatch(r'[A-Za-z0-9._-]+', model):
        raise ValueError('Configure GEMINI_MODEL with a bare Gemini model ID.')
    try:
        response = requests.post(
            f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',
            headers={'x-goog-api-key': key},
            json={
                'systemInstruction': {'parts': [{'text': system}]},
                'contents': [{'role': 'user', 'parts': [{'text': query}]}],
                # Request the same constrained plan schema; local validation below
                # still rejects unsupported fields and out-of-range values.
                'generationConfig': {'responseMimeType': 'application/json',
                                     'responseJsonSchema': PLAN_SCHEMA,
                                     'maxOutputTokens': 8192},
            }, timeout=(10, 90),
        )
    except requests.RequestException:
        raise ValueError('Gemini could not be reached. Please retry shortly.') from None
    # Log safe server-side diagnostics before preserving the existing UI errors.
    # This distinguishes 401 from 403 without changing benchmark error handling.
    if response.status_code != 200:
        log_gemini_failure(response, key)
    # Do not echo raw provider errors, request headers, or keys into the public UI.
    if response.status_code in (401, 403):
        raise ValueError('Gemini authentication failed. Check the server API key and project access.')
    if response.status_code == 429:
        raise ValueError('Gemini quota or rate limit reached. Check billing or retry later.')
    if response.status_code != 200:
        raise ValueError('Gemini request failed. Check the configured model and service availability.')
    try:
        payload = response.json()
        # Accept only a complete, unblocked candidate. Truncation or safety
        # filtering must never apply a partial plan or overwrite previous results.
        if payload.get('promptFeedback', {}).get('blockReason'):
            raise ValueError('blocked')
        candidates = payload.get('candidates', [])
        if len(candidates) != 1 or candidates[0].get('finishReason') != 'STOP':
            raise ValueError('incomplete')
        parts = candidates[0].get('content', {}).get('parts', [])
        # Thinking-model parts are not the final structured answer.
        envelope = json.loads(''.join(part['text'] for part in parts
                                      if 'text' in part and not part.get('thought')))
        if set(envelope) != {'supported', 'plan'} or type(envelope['supported']) is not bool:
            raise ValueError('invalid envelope')
        plan = validate_plan(envelope['plan'])
    except (ValueError, TypeError, KeyError, AttributeError):
        raise ValueError('Gemini did not return a complete valid query plan. Please rephrase or retry.') from None
    if not envelope['supported']:
        raise ValueError('This request requires unavailable data or constraints. Use lunar bounds, TiO2, optical maturity, modeled exposure ranking, and candidate count.')
    return plan

# MoonScout.ipynb cell 7
# export: core.py

# rank_sites(df, plan) returns up to top_n samples within the inclusive lunar
# bounds and above the TiO2 threshold, after validating the plan.
def rank_sites(df, plan):
    validate_plan(plan)
    eligible = df[df.longitude.between(plan['west'],plan['east']) & df.latitude.between(plan['south'],plan['north']) & (df.tio2>=plan['minimum_tio2'])].copy()
    
    # Balanced/TiO2/exposure rankings sort highest first; maturity sorts lowest OMAT first.
    # Use site_id as a stable secondary sort key when primary values tie.
    key, ascending = {'balanced':('score',False),'tio2':('tio2',False),'maturity':('omat',True),'exposure':('solar_wind_exposure',False)}[plan['priority']]
    return eligible.sort_values([key,'site_id'],ascending=[ascending,True]).head(int(plan['top_n']))

# MoonScout.ipynb cell 8
# export: core.py

# explain(result, plan) builds a deterministic text summary from the actual
# shortlist and its leading sample; no LLM or additional measurements are used.
def explain(result, plan):
    
    # Report an empty shortlist explicitly rather than silently relaxing constraints.
    if result.empty:
        return 'No samples meet these constraints. Expand the region or lower the minimum TiO2; constraints have not been relaxed automatically.'
    
    # Use the first ranked row and state the limits of these prospecting proxies.
    row = result.iloc[0]
    prefix = 'Imported raster samples: '
    return (f'{prefix}{len(result)} candidates ranked by {plan["priority"]}. '
            f'Leading sample {row.site_id} is at {row.latitude:.2f}°N, {row.longitude:.2f}°E, '
            f'with TiO2 {row.tio2:.2f} wt%, OMAT {row.omat:.3f}, and {row.terrain_model} terrain group {row.cluster} '
            f'(features: {row.terrain_features}). '
            f'Modeled relative solar-wind exposure is {row.solar_wind_exposure:.3f} on a 0-1 scale '
            f'(shielded fraction {EXPOSURE_SHIELDED_FRACTION:.2f}; not measured flux). '
            'These proxies support follow-up investigation; they do not measure helium-3 or establish landing suitability.')
