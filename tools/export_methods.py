"""Build the portfolio's reproducible clustering snapshot from publisher rasters.

Run python -m tools.export_methods after installing requirements.txt. This does not call Gemini or change app state.
"""
import hashlib
import html
import json
from pathlib import Path
import platform
import subprocess
from datetime import datetime, timezone
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import sklearn
from core import fit_terrain, EXPOSURE_MODEL, PROSPECTIVITY_MODEL
from rasters import load_sources

ROOT=Path(__file__).resolve().parents[1]


def main():
    raw,provenance=load_sources()
    data,silhouette=fit_terrain(raw)
    profile=data.groupby('cluster').agg(samples=('site_id','count'),mean_tio2=('tio2','mean'),
                                       mean_omat=('omat','mean'),mean_exposure=('solar_wind_exposure','mean')).reset_index()
    points=data.sample(n=min(2000,len(data)),random_state=530)
    dest=ROOT/'docs/assets/methods';dest.mkdir(parents=True,exist_ok=True)
    data.to_csv(dest/'terrain-assignments.csv',index=False)
    profile.to_csv(dest/'terrain-profiles.csv',index=False)
    points[['site_id','tio2','omat','solar_wind_exposure','cluster']].to_csv(dest/'plot-samples.csv',index=False)
    try: revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    except (OSError,subprocess.CalledProcessError): revision=None
    report=dict(recorded_at_utc=datetime.now(timezone.utc).isoformat(),reference_commit=revision,
                scope='Static full-survey snapshot; app exports use the currently loaded session data.',
                python=platform.python_version(),sklearn=sklearn.__version__,matplotlib=matplotlib.__version__,
                source_sha256={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest()
                               for name in ['core.py','rasters.py','tools/export_methods.py']},
                terrain_diagnostics=data.attrs['terrain_diagnostics'],exposure_model=EXPOSURE_MODEL,
                prospectivity_model=PROSPECTIVITY_MODEL,source_provenance=provenance,
                plot_samples=len(points),plot_seed=530,profiles=profile.to_dict('records'))
    palette=['#70e1c4','#f5b86b','#9898f0','#eb83ae','#61b5f4','#e6dc70']
    with plt.rc_context({'svg.fonttype':'none','font.size':11,'axes.labelcolor':'#e4edef',
                         'text.color':'#e4edef','xtick.color':'#b9c7d1','ytick.color':'#b9c7d1',
                         'axes.edgecolor':'#52616b','axes.facecolor':'#101d27','figure.facecolor':'#101d27'}):
        for field,label,filename in [('omat','Optical maturity (OMAT)','tio2-omat.svg'),
                                     ('solar_wind_exposure','Modeled exposure F (0–1)','tio2-exposure.svg')]:
            fig,ax=plt.subplots(figsize=(7,4.8),layout='constrained')
            for group,color in enumerate(palette):
                subset=points[points.cluster.astype(str)==str(group)]
                ax.scatter(subset.tio2,subset[field],s=13,alpha=.55,color=color,label=str(group),edgecolors='none')
            ax.set(xlabel='TiO₂ (wt%)',ylabel=label)
            ax.grid(alpha=.12);ax.set_axisbelow(True)
            legend=ax.legend(title='Terrain group',ncol=6,loc='upper center',bbox_to_anchor=(.5,1.22),
                             frameon=False,handletextpad=.2,columnspacing=.9)
            for text in legend.get_texts():text.set_color('#e4edef')
            fig.savefig(dest/filename,format='svg',metadata={'Date':None})
            plt.close(fig)
    report['artifact_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                              for p in dest.iterdir() if p.suffix in ['.csv','.svg']}
    (dest/'snapshot.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8',newline='\n')
    rows=''.join(f'<tr><th scope="row">{html.escape(str(r.cluster))}</th><td>{r.samples:,}</td><td>{r.mean_tio2:.3f}</td><td>{r.mean_omat:.3f}</td><td>{r.mean_exposure:.3f}</td></tr>' for r in profile.itertuples())
    value='Unavailable' if silhouette is None else f'{silhouette:.3f}'
    fragment=f'''<div class="verification-stats"><div><strong>{value}</strong><span>K-means silhouette · {report['terrain_diagnostics']['silhouette_samples']:,} samples</span></div><div><strong>{len(data):,}</strong><span>samples in the full-survey fit</span></div><div><strong>{len(points):,}</strong><span>shared samples in each scatterplot</span></div></div>
    <p class="caption">Snapshot generated {report['recorded_at_utc'][:10]} UTC from the publisher rasters. Higher silhouette indicates stronger distance separation, not better helium-3 prediction. These diagnostics cover all valid paired inputs before the shortlist’s TiO₂ filter.</p>
    <div class="table-scroll"><table class="results-table"><caption>Terrain profiles — physical-unit means, not prospecting ranks</caption><thead><tr><th scope="col">Group</th><th scope="col">Samples</th><th scope="col">Mean TiO₂ (wt%)</th><th scope="col">Mean OMAT</th><th scope="col">Mean exposure F</th></tr></thead><tbody>{rows}</tbody></table></div>'''
    page=ROOT/'docs/index.html';source=page.read_text(encoding='utf-8')
    start='<!-- METHODS-SNAPSHOT:START -->';end='<!-- METHODS-SNAPSHOT:END -->'
    before,remaining=source.split(start,1);_,after=remaining.split(end,1)
    page.write_text(before+start+'\n'+fragment+'\n'+end+after,encoding='utf-8',newline='\n')
    print(f'Exported {len(data):,} assignments, {len(profile)} profiles, two plots; silhouette={value}.')


if __name__=='__main__':main()
