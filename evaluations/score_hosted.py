"""Score the recorded public UI evidence without calling Gemini."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from evaluations.run import ROOT, DATASET, check_turn, load_cases, summary


def main():
    from rasters import load_sources
    import core
    path=Path(__file__).with_name('hosted-observations.json')
    evidence=json.loads(path.read_text(encoding='utf-8'))
    cases={c['id']:c for c in load_cases()}
    raw,provenance=load_sources(); data,_=core.fit_terrain(raw)
    results=[]
    for item in evidence['cases']:
        case=cases[item['id']]
        result=dict(id=case['id'],category=case['category'])
        if item.get('error'):
            result.update(status='unscored' if item['error']=='provider_error' else 'failed', reason=item['error'])
        else:
            row_text=item['rows']
            if row_text=='default':row_text=evidence['default_rows']
            elif row_text=='default_first_five':row_text=evidence['default_rows'][:5]
            rows=[]
            for line in row_text or []:
                parts=line.split()
                rows.append(dict(site_id=parts[1],**dict(zip(
                    ['prospectivity_index','latitude','longitude','tio2','omat','solar_wind_exposure'],
                    map(float,parts[2:8])))))
            observed=dict(action=item['observed_action'],plan=dict(evidence['default_plan'],**item['plan_overrides']),
                          response=item['response_excerpt'],rows=rows)
            checks=check_turn(observed,case['turns'][-1],data,ui=True)
            result['final_turn_checks']=checks
            # Do not turn positive multi-turn replies into full passes without intermediate state evidence.
            if not all(checks.values()):
                result['status']='failed'
            elif item.get('capture_gap'):
                result.update(status='unscored',reason='incomplete_intermediate_state_capture',
                              note=item['capture_gap'])
            else:
                result['status']='passed'
        results.append(result)
    report=dict(mode='hosted_ui',recorded_at_utc=datetime.now(timezone.utc).isoformat(),
                observed_date=evidence['observed_date'],model=evidence['model_label'],url=evidence['url'],
                application_reference_commit=evidence['application_reference_commit'],
                dataset_sha256=hashlib.sha256(DATASET.read_bytes()).hexdigest(),
                observations_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                scorer_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                source_provenance=provenance,results=results,summary=summary(results),
                scope='Public behavior inferred from response, final controls and three-decimal table rows. Private routing JSON unavailable. Intermediate state gaps remain unscored. One recorded replay after pilots; not a repeated reliability estimate.')
    destination=ROOT/'evaluations/results/hosted-v2.json'
    destination.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report['summary'],indent=2))


if __name__=='__main__':main()
