"""Reproducible 32-case chat evaluation; python -m evaluations.run --help."""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
from datetime import datetime, timezone
import core

ROOT = Path(__file__).resolve().parents[1]
DATASET = Path(__file__).with_name('moonscout_benchmarks.jsonl')


def load_cases():
    cases = [json.loads(line) for line in DATASET.read_text(encoding='utf-8').splitlines()]
    assert len(cases) == 32 and len({case['id'] for case in cases}) == 32
    for case in cases:
        core.validate_plan(case['initial_plan'])
        for turn in case['turns']:
            core.validate_plan(turn['expected_plan'])
            assert turn['expected_action'] in core.CHAT_ACTIONS
    return cases


def oracle_rows(data, plan):
    """Compute the literature predictor independently of fitted index/rank_sites."""
    rows = []
    for r in data.itertuples():
        if not (plan['west'] <= r.longitude <= plan['east'] and
                plan['south'] <= r.latitude <= plan['north'] and
                max(2, plan['minimum_tio2']) <= r.tio2 <= 15 and 0 < r.omat <= 1):
            continue
        a = math.radians(abs((r.longitude+180) % 360-180))
        if a <= math.pi/4:
            g = 2 + math.sin(a-math.pi/4)-math.sin(a+math.pi/4)
        elif a < 3*math.pi/4:
            g = 1 + math.sin(a-math.pi/4)
        else:
            g = 2
        f = math.cos(math.radians(r.latitude))*g/2
        index = r.tio2*f/r.omat
        if math.isfinite(index):
            rows.append(dict(site_id=r.site_id, prospectivity_index=index,
                             latitude=r.latitude, longitude=r.longitude, tio2=r.tio2,
                             omat=r.omat, solar_wind_exposure=f))
    return sorted(rows, key=lambda r: (-r['prospectivity_index'], r['site_id']))[:int(plan['top_n'])]


def plans_match(a, b):
    return set(a) == set(b) and all(
        a[k] == b[k] if isinstance(b[k], str) else
        isinstance(a[k], (int, float)) and math.isclose(a[k], b[k], abs_tol=1e-6)
        for k in b)


def check_turn(observed, expected, data, ui=False):
    """Score behavior/evidence; UI plans have float32 and tables 3-decimal precision."""
    checks = {'action': observed['action'] == expected['expected_action'],
              'plan': plans_match(observed['plan'], expected['expected_plan']),
              'response': bool(observed['response'].strip()),
              'required_evidence': all(t in observed['response'] for t in expected['required_text'])}
    oracle = oracle_rows(data, expected['expected_plan'])
    actual = observed['rows']
    checks['shortlist_ids'] = [r['site_id'] for r in actual] == [r['site_id'] for r in oracle]
    checks['shortlist_values'] = checks['shortlist_ids'] and all(
        math.isclose(float(a[key]), b[key], rel_tol=1e-10, abs_tol=.000501 if ui else 1e-10)
        for a,b in zip(actual,oracle) for key in b if key != 'site_id')
    return checks


def fixture_request(turn):
    """Explicit expected routing fixture for offline harness tests only."""
    return dict(action=turn['expected_action'], plan=copy.deepcopy(turn['expected_plan']),
                site_ids=turn['parameters'].get('site_ids',[]), ranks=turn['parameters'].get('ranks',[]),
                groups=turn['parameters'].get('groups',[]), regions=turn['parameters'].get('regions',[]),
                clarification='Which candidates or objective should I use?' if turn['expected_action']=='clarify' else '')


def execute_case(case, data, mode, model, key):
    current=copy.deepcopy(case['initial_plan']); previous=None; pending=None; records=[]; turns=[]
    for expected in case['turns']:
        visible=core.rank_sites(data,current)
        context={'shortlist':[dict(rank=i+1,site_id=r.site_id) for i,r in enumerate(visible.itertuples())],
                 'groups':sorted(data.cluster.unique().tolist()),'previous_plan':previous,'pending_request':pending}
        error=None
        try:
            if mode=='fixture':
                request=fixture_request(expected)
            elif mode=='baseline':
                request=dict(action='search',plan=dict(current),site_ids=[],ranks=[],groups=[],regions=[],clarification='')
            else:
                request=core.plan_chat(expected['prompt'],current,context,api_key=key,model=model)
            outcome=core.execute_analysis(request,data,current,records)
            if outcome['action']=='clarify':
                pending={'original':pending['original'] if pending else expected['prompt'],
                         'question':outcome['text'],'latest_reply':expected['prompt']}
            else:
                pending=None
                if outcome['action']=='search': previous,current=dict(current),dict(outcome['plan'])
                records.append(dict(outcome,request=request))
            action=outcome['action'];response=outcome['text']
        except ValueError as exc:
            message=str(exc)
            provider=any(t in message for t in ['authentication failed','quota or rate limit','could not be reached','request failed','Configure GEMINI'])
            error='provider_error' if provider else 'model_or_validation_error'
            action='error';response=message
        # Only public evidence, never raw provider bodies or environment contents.
        response=response.replace(key,'[REDACTED]') if key else response
        frame=core.rank_sites(data,current)
        rows=frame[['site_id','prospectivity_index','latitude','longitude','tio2','omat','solar_wind_exposure']].to_dict('records')
        observed=dict(action=action,plan=dict(current),response=response,rows=rows,error=error)
        observed['checks']=check_turn(observed,expected,data)
        observed['status']='unscored' if error=='provider_error' else ('passed' if all(observed['checks'].values()) else 'failed')
        turns.append(observed)
    status='failed' if any(t['status']=='failed' for t in turns) else ('unscored' if any(t['status']=='unscored' for t in turns) else 'passed')
    return dict(id=case['id'],category=case['category'],status=status,turns=turns)


def summary(results):
    def counts(items):
        passed=sum(r['status']=='passed' for r in items);failed=sum(r['status']=='failed' for r in items)
        return dict(cases=len(items),passed=passed,failed=failed,unscored=len(items)-passed-failed,
                    scored=passed+failed,accuracy=passed/(passed+failed) if passed+failed else None)
    return dict(overall=counts(results),by_category={c:counts([r for r in results if r['category']==c])
                for c in sorted({r['category'] for r in results})})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['fixture','baseline','live'],default='live')
    parser.add_argument('--dry-run',action='store_true')
    parser.add_argument('--epochs',type=int,default=1)
    parser.add_argument('--model',default=core.GEMINI_MODEL)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args()
    if args.epochs<1:parser.error('--epochs must be positive')
    cases=load_cases()
    if args.dry_run:print(f'Validated {len(cases)} cases / {sum(len(c["turns"]) for c in cases)} turns; no API calls.');return 0
    key=os.getenv('GEMINI_API_KEY','').strip()
    if args.mode=='live' and not key:parser.error('Local live mode requires GEMINI_API_KEY. A hosted Streamlit secret is not accessible here; use the hosted UI protocol.')
    from rasters import load_sources
    raw,provenance=load_sources();data,_=core.fit_terrain(raw)
    results=[]
    for epoch in range(1,args.epochs+1):
        for case in cases:
            result=execute_case(case,data,args.mode,args.model,key);result['epoch']=epoch;results.append(result)
            print(f'{case["id"]} epoch {epoch}: {result["status"]}',flush=True)
    report=dict(mode=args.mode,recorded_at_utc=datetime.now(timezone.utc).isoformat(),model=args.model if args.mode=='live' else None,
                dataset_sha256=hashlib.sha256(DATASET.read_bytes()).hexdigest(),
                source_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ['core.py','app.py','rasters.py','evaluations/run.py']},
                source_provenance=provenance,results=results,summary=summary(results),
                scope='Local core chat workflow; not hosted UI. Fixture mode bypasses the LLM and is never an LLM accuracy result.')
    output=args.output or ROOT/'evaluations/results'/f'{args.mode}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S}.json'
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    print(json.dumps(report['summary']['overall']));print(output)
    return 0 if all(r['status']=='passed' for r in results) else 1


if __name__=='__main__':raise SystemExit(main())
