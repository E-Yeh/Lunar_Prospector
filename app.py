# GENERATED FROM MoonScout.ipynb. Edit the notebook, not this file.
# MoonScout.ipynb cell 15
# export: app.py

# This cell defines the Streamlit page at module scope: Streamlit reruns it
# on interaction, while session_state preserves loaded data and user settings.
import json
import os
import numpy as np
import streamlit as st
import leafmap.foliumap as leafmap
import folium
from branca.element import MacroElement, Template
# Altair (bundled with Streamlit) displays the clustering inputs.
import altair as alt
from core import DEFAULT, fit_terrain, plan_chat, execute_analysis, rank_sites, explain, GEMINI_API_KEY, GEMINI_MODEL, EXPOSURE_MODEL, TERRAIN_FEATURE_LABEL, TERRAIN_GROUPS, PROSPECTIVITY_MODEL
from rasters import load_sources, SOURCE_PAGES

# Configure the browser page and inject the interface's compact visual styling.
st.set_page_config(page_title='MoonScout | Lunar prospecting', page_icon='🌘', layout='wide')
st.markdown('''<style>.block-container{padding-top:2rem}h1{letter-spacing:-1.8px} div[data-testid="stMetric"]{background:#151e2d;padding:12px;border-radius:12px} div[data-testid="stMetricValue"]{font-size:1.4rem} .eyebrow{color:#76e0c5;letter-spacing:3px;font-size:12px}</style>''',unsafe_allow_html=True)

# Reset stale fitted tables and conversation labels when the policy changes.
if st.session_state.get('data_policy_version') != 11:
    st.session_state.clear()
    st.session_state.update(data_policy_version=11, data=None, silhouette=None, provenance=[], plan=dict(DEFAULT), history=[], analyses=[], pending_request=None, previous_plan=None)

# Read server configuration without displaying or storing credentials in chat.
# Streamlit secrets take precedence over environment variables and code defaults.
def server_setting(name, default=''):
    try:
        value = st.secrets.get(name)
    except FileNotFoundError:
        value = None
    return str(value or os.getenv(name) or default).strip()

api_key = server_setting('GEMINI_API_KEY', GEMINI_API_KEY)
model = server_setting('GEMINI_MODEL', GEMINI_MODEL)

# Navigation and query-engine status. All questions use Gemini.
with st.sidebar:
    st.markdown('### 🌘 MoonScout')
    st.caption('LUNAR PROSPECTING WORKSPACE')
    page = st.radio('Workspace', ['Explore','Methods & project'],label_visibility='collapsed')
    st.caption(f'K-means · {TERRAIN_GROUPS} terrain groups')
    st.caption('Clustering inputs: TiO₂, OMAT, and modeled exposure.')
    st.divider()
    st.caption('QUERY ENGINE')
    st.caption(f'Gemini · {model}')
    if not api_key:
        st.warning('Set GEMINI_API_KEY in the app secrets to enable questions.')
    st.divider()
    st.write('No dataset loaded' if st.session_state.data is None else 'Source raster data')
    if st.session_state.data is not None:
        st.caption(f'{len(st.session_state.data):,} valid samples · {TERRAIN_GROUPS} terrain groups')

# Display the shared title and approved-source description on both pages.
st.title('🌘 MoonScout')
st.subheader('A shortlist for your next lunar investigation')
st.caption('Compare titanium abundance, optical maturity, and modeled solar-wind exposure. Build a shortlist for further investigation.')
st.caption('Remote-sensing layers: LROC WAC TiO₂ and USGS Kaguya MI OMAT. Solar-wind exposure is a geographic model.')

# Explore loads real source data once per session, fits terrain groups,
# and stores data, silhouette, and provenance for later reruns.
if page == 'Explore':
    if st.session_state.data is None:
        try:
            with st.status('Loading approved lunar datasets…', expanded=True) as status:
                data, provenance = load_sources(st.write)
                # Fit once on all source rows; shortlist filters do not refit groups.
                st.write('Fitting terrain groups from TiO₂, OMAT, and modeled exposure')
                clustered,silhouette=fit_terrain(data)
                st.session_state.update(data=clustered, silhouette=silhouette, provenance=provenance)
                status.update(label='Source datasets loaded', state='complete', expanded=False)
            st.rerun()
        
        # A loading failure stops the page and offers retry; no substitute data is used.
        except Exception as error:
            st.error(f'The approved source datasets could not be loaded: {error}')
            st.info('No substitute data is used. Check the server connection and retry.')
            if st.button('Retry source loading'):
                st.rerun()
            st.stop()
    st.caption('Automatically loaded • LROC scientific abundance tiles + USGS OMAT 4 ppd overview • 2° sampling grid')
    
    # Read the current plan, then collect region and ranking edits in a form
    # so they are validated and applied together on submission.
    # Map, shortlist, and exports share the same fitted terrain labels.
    active_data=st.session_state.data
    plan=st.session_state.plan
    with st.expander('Search region & filters',expanded=False):
        with st.form('controls'):
            cols=st.columns(4)
            # Match the input limits to the geographic limits enforced by validate_plan.
            values={key:cols[i].number_input(key.title(),min_value=-180. if key in ['west','east'] else -50.,
                    max_value=180. if key in ['west','east'] else 50.,value=float(plan[key]))
                    for i,key in enumerate(['west','east','south','north'])}
            cols=st.columns(2)
            values['minimum_tio2']=cols[0].number_input('Minimum TiO₂ (wt%)',2.,15.,float(plan['minimum_tio2']))
            values['top_n']=cols[1].number_input('Candidates',1,50,int(plan['top_n']))
            values['priority']='prospectivity'
            if st.form_submit_button('Apply constraints'):
                from core import validate_plan
                try:
                    validated=validate_plan(values)
                    st.session_state.previous_plan=dict(st.session_state.plan)
                    st.session_state.pending_request=None
                    st.session_state.plan=validated
                    st.rerun()
                except ValueError as error:
                    st.error(str(error))
    
    # Separate spatial inspection from conversation; both share one search state.
    # Process chat first so a submitted search updates the map in this same run;
    # Streamlit containers keep their reserved visual order regardless of fill order.
    map_section, chat_section=st.tabs(['Map & shortlist','Ask MoonScout'])
    with chat_section:
        st.subheader('Ask MoonScout')
        st.caption('Try “Find the top 5 prospecting candidates”, then “Explain why candidate 1 ranks first” or “Compare candidates 1 and 3”. Search changes update Map & shortlist. You can also ask about terrain groups, coverage, or two bounded regions.')
        with st.form('question',clear_on_submit=True):
            question=st.text_area('Prospecting question',placeholder='Find the best spots',height=105)
            run=st.form_submit_button('Ask MoonScout',type='primary', disabled=not api_key)
        
        # On submission, parse and validate the question, rank real samples, and
        # create a grounded summary before committing the new plan and conversation.
        if run:
            try:
                with st.spinner('Interpret → clarify or analyze → report evidence'):
                    # The router sees only identifiers and bounded state. Calculations
                    # and evidence stay in Python; previous prose is not a tool input.
                    visible=rank_sites(active_data,st.session_state.plan)
                    context={'shortlist': [{'rank':i+1,'site_id':row.site_id} for i,(_,row) in enumerate(visible.iterrows())],
                             'groups':sorted(active_data.cluster.unique().tolist()),
                             'previous_plan':st.session_state.previous_plan,
                             'pending_request':st.session_state.pending_request}
                    request=plan_chat(question,st.session_state.plan,context,api_key=api_key,model=model)
                    outcome=execute_analysis(request,active_data,st.session_state.plan,st.session_state.analyses)
                if outcome['action']=='clarify':
                    # Keep the original request and clarification so a short reply
                    # like "1 and 3" can resolve it without modifying the shortlist.
                    pending=st.session_state.pending_request
                    original=pending['original'] if pending else question
                    st.session_state.pending_request={'original':original,'question':outcome['text'],'latest_reply':question}
                else:
                    st.session_state.pending_request=None
                    if outcome['action']=='search':
                        st.session_state.previous_plan=dict(st.session_state.plan)
                        st.session_state.plan=outcome['plan']
                    # Record exact parameters and evidence for reproducible recaps.
                    st.session_state.analyses.append(dict(outcome,request=request))
                st.session_state.history.append((question,outcome['text'],f'Gemini routing · Python analysis · {model}'))
            except Exception as error:
                st.error(f'Query stopped; previous results retained. {error}')
        
        # Show the four most recent exchanges and identify which query engine ran.
        for question,response,engine in st.session_state.history[-4:]:
            with st.chat_message('user'): st.write(question)
            with st.chat_message('assistant'):
                st.write(response)
                st.caption(engine)
        if st.session_state.pending_request:
            st.caption('Awaiting clarification; the search settings and results are unchanged.')
            if st.button('Cancel clarification'):
                st.session_state.pending_request=None
                st.rerun()
        if st.button('Clear conversation'):
            # Clear evidence and pending intent together so summaries cannot expose
            # analyses from a conversation the user has explicitly cleared.
            st.session_state.analyses=[]
            st.session_state.pending_request=None
            st.session_state.history=[]
            st.rerun()
        
        # Expose the processing steps and exact current plan for inspection.
        # Feature removed 
        #with st.expander('Workflow trace'):
            #st.write('1. Route to a supported search or analysis.\n2. Validate parameters; clarify missing selections.\n3. Calculate from the fitted source samples.\n4. Report numeric evidence and limitations.\n5. Retain settings unless explicitly searching.')
            #st.json(st.session_state.plan)
    
    # Recompute the shortlist from current constraints and define summary metrics
    # and the selected display field (TiO2, OMAT, cluster ID, or modeled exposure).
    with map_section:
        result=rank_sites(active_data,st.session_state.plan)
        st.subheader('Map & shortlist')
        st.caption('Ranked by TiO₂ × solar-wind exposure / OMAT. Higher values indicate stronger relative prospectivity, not measured helium-3. Open Ask MoonScout to compare or explain candidates.')
        summary=st.columns(3)
        summary[0].metric('Candidates shown',len(result))
        summary[1].metric('Top prospectivity index',f'{result.iloc[0].prospectivity_index:.2f}' if len(result) else 'Unavailable')
        summary[2].metric('Sampling grid','2°')
        st.caption(f"Terrain labels: K-means; features: {TERRAIN_FEATURE_LABEL}. Numbers/colors are local to each fit, not matching geological classes. The map does not cover the moon's poles (beyond ±50° latitude).")
        layer=st.selectbox('Surface layer',['Prospectivity index','TiO₂ abundance','Optical maturity','Terrain groups','Modeled solar-wind exposure'])
        
        imagery_opacity=st.slider('LROC imagery opacity',0.0,1.0,0.25,0.05,
                                  help='Reduce opacity to see the selected scientific surface layer beneath the imagery.')
        # EPSG:4326 supplies the degree-based tile grid supported by LROC WMS.
        # It keeps longitude/latitude overlays aligned; do not use Earth distance tools.
        # Keep map navigation bounded by the same full survey footprint as the controls.
        m=leafmap.Map(max_bounds=True,min_lat=-50,max_lat=50,min_lon=-180,max_lon=180,
                      max_bounds_viscosity=1.0,zoom_snap=0,zoom_animation=False,center=[0,0],zoom=1,tiles=None,crs='EPSG4326',draw_control=False,
                      measure_control=False,fullscreen_control=False,latlon_control=False,
                      search_control=False,scale_control=False)
        # Add exactly one fullscreen control explicitly. Leafmap forwards its flag
        # to Leaflet and also adds a plugin, which can create duplicate buttons.
        folium.plugins.Fullscreen().add_to(m)
        
        # Remove any default Earth tile layers that the map constructor may add.
        for key in list(m._children):
            if isinstance(m._children[key],folium.raster_layers.TileLayer): del m._children[key]
        data=active_data
        
        # Keep the scientific raster at the full survey extent. Search bounds
        # filter candidates only; a separate border indicates the selected region.
        region=data[data.longitude.between(-180,180) & data.latitude.between(-50,50)]
        field={'Prospectivity index':'prospectivity_index','TiO₂ abundance':'tio2','Optical maturity':'omat','Terrain groups':'cluster','Modeled solar-wind exposure':'solar_wind_exposure'}[layer]
        
        # Define categorical cluster colors; continuous layers use a separate ramp.
        colors=['#70e1c4','#f5b86b','#9898f0','#eb83ae','#61b5f4','#e6dc70']
        
        # Reconstruct the imported regular grid as a small RGBA raster overlay.
        if len(region):
            # Recover the full survey grid, ordering latitude north-to-south to match
            # the image overlay's upper origin.
            xs=np.sort(np.asarray(data.attrs.get('grid_longitudes',data.longitude.unique())))
            ys=np.sort(np.asarray(data.attrs.get('grid_latitudes',data.latitude.unique())))[::-1]
            xs=xs[(xs>=-180)&(xs<=180)]; ys=ys[(ys>=-50)&(ys<=50)]
            if len(xs)>1 and len(ys)>1:
                
                # Initialize transparent RGBA cells; unobserved locations stay transparent.
                # Coordinate-to-index dictionaries place each real sample in its grid cell.
                grid=np.zeros((len(ys),len(xs),4),dtype=np.uint8)
                xidx={x:i for i,x in enumerate(xs)}; yidx={y:i for i,y in enumerate(ys)}
                
                # Scale continuous colors to the visible region's min/max; cluster colors
                # use discrete IDs. The fallback denominator handles a constant-valued region.
                low,high=region[field].astype(float).min(),region[field].astype(float).max()
                # Exposure uses the global 0..1 reference so colors remain comparable
                # across regions; measured layers retain their existing local scaling.
                if field == 'solar_wind_exposure':
                    low, high = 0., 1.
                for row in region.itertuples():
                    value=float(getattr(row,field))
                    if not np.isfinite(value):
                        continue  # Transparent = unavailable, never a zero prospectivity value.
                    t=(value-low)/(high-low or 1)
                    color=colors[int(row.cluster)] if field=='cluster' else None
                    rgb=[int(color[i:i+2],16) for i in (1,3,5)] if color else [int(35+210*t),int(65+130*t),int(90+30*t)]
                    grid[yidx[row.latitude],xidx[row.longitude]]=[*rgb,210]
                
                # Extend overlay bounds by half a grid spacing so samples sit at cell centers.
                dx=(xs[1]-xs[0])/2; dy=abs(ys[1]-ys[0])/2
                folium.raster_layers.ImageOverlay(grid,bounds=[[ys[-1]-dy,xs[0]-dx],[ys[0]+dy,xs[-1]+dx]],name=layer,origin='upper').add_to(m)
        
        # Stream the publisher's WAC_GLOBAL 100 m/px mosaic as zoom-dependent
        # tiles. This is visual context only: it does not change the 2-degree
        # scientific samples, clustering, scores, or inferred data coverage.
        # A dedicated pane fixes stacking even when layers are toggled: scientific
        # image overlays use pane 400, imagery 450, and candidate markers 600.
        folium.map.CustomPane('lroc_imagery',z_index=450,pointer_events=False).add_to(m)
        folium.raster_layers.WmsTileLayer(
            url='https://wms1.im-ldi.com/',layers='luna_wac_global',
            name='LROC WAC global imagery (100 m/px source)',
            fmt='image/png',version='1.1.1',transparent=True,
            attr='LROC WAC / NASA / GSFC / Arizona State University',
            overlay=True,control=True,show=True,opacity=imagery_opacity,
            pane='lroc_imagery',bounds=[[-50,-180],[50,180]],no_wrap=True,
            # At zoom 8 this degree grid requests about 83 m per pixel at the
            # lunar equator, already finer than the source. Further zoom enlarges
            # these tiles rather than implying additional measured detail.
            max_native_zoom=8,max_zoom=24).add_to(m)

        # Add numbered shortlist markers with exact coordinates, proxy values,
        # and terrain labels; the viewing extent is independent of search bounds.
        for rank,row in enumerate(result.itertuples(),1):
            popup=f'#{rank} · {row.site_id}<br>{row.latitude:.2f}°N, {row.longitude:.2f}°E<br>Prospectivity index {row.prospectivity_index:.3f}<br>TiO₂ {row.tio2:.2f} wt%<br>OMAT {row.omat:.3f}<br>Modeled exposure {row.solar_wind_exposure:.3f} (0–1)<br>{row.terrain_model} terrain {row.cluster}'
            folium.Marker([row.latitude,row.longitude],tooltip=f'#{rank} {row.site_id}',popup=popup,
                icon=folium.DivIcon(html=f'<div style="background:#76e0c5;color:#101722;border:2px solid white;border-radius:50%;width:25px;height:25px;text-align:center;font-weight:bold">{rank}</div>')).add_to(m)
        p=st.session_state.plan
        # Outline the selected search box above both rasters but below markers.
        # No fill obscures the imagery, and the border remains visible at opacity 1.
        folium.map.CustomPane('search_border',z_index=550,pointer_events=False).add_to(m)
        folium.Rectangle([[p['south'],p['west']],[p['north'],p['east']]],
                         color='#ffb000',weight=3,dash_array='8 5',fill=False,
                         pane='search_border',interactive=False).add_to(m)
        m.fit_bounds([[-50,-180],[50,180]],padding=(12,12))

        # WMS bounds prevent requests for wholly external tiles but do not trim
        # tiles straddling +/-50 degrees. Clip the entire imagery pane in Leaflet
        # layer coordinates so those edge tiles cannot show polar imagery.
        # Recompute after zoom/pan/resize; disabling zoom animation avoids a frame
        # where tile scaling and the geographic clipping rectangle disagree.
        clip_imagery=MacroElement()
        clip_imagery._template=Template("""
        {% macro script(this, kwargs) %}
        (function () {
            var map = {{ this._parent.get_name() }};
            function clipLrocToSurvey() {
                // Layer points share the imagery pane's coordinate system.
                var northwest = map.latLngToLayerPoint([50, -180]);
                var southeast = map.latLngToLayerPoint([-50, 180]);
                map.getPane('lroc_imagery').style.clip = 'rect(' +
                    northwest.y + 'px, ' + southeast.x + 'px, ' +
                    southeast.y + 'px, ' + northwest.x + 'px)';
            }
            map.whenReady(clipLrocToSurvey);
            map.on('move zoom viewreset resize', clipLrocToSurvey);
            map.on('resize', function () {
                // Fullscreen and responsive layout changes still frame the survey.
                map.fitBounds([[-50, -180], [50, 180]], {padding: [12, 12]});
                clipLrocToSurvey();
            });
        })();
        {% endmacro %}
        """)
        clip_imagery.add_to(m)
        # Leafmap's Streamlit helper uses a deprecated HTML component. Render
        # the same app-generated map HTML through Streamlit's current iframe API.
        # Keep the helper's layer control and the existing 410-pixel map height.
        # This HTML contains our map configuration and numeric source values;
        # never insert user questions or model-generated HTML into this iframe.
        m.add_layer_control()
        st.iframe(m.to_html(), height=410)
        st.caption('Lunar longitude/latitude · Orange dashed border = selected search region. Layers retain the full -180 to 180 longitude, -50 to 50 latitude extent. LROC WAC imagery is on top; use its opacity slider or the map layer menu to reveal the sampled scientific layer. Continuous layers: dark = low, gold = high. Terrain groups: mint 0 · gold 1 · violet 2 · pink 3 · blue 4 · yellow 5.')
        st.caption('Imagery streams from the LROC WMS service and may load slowly or be unavailable. Its 100 m/px source resolution does not increase the resolution of the prospecting measurements.')
        st.markdown('[LROC WAC_GLOBAL imagery source](https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_GLOBAL)')
        if field == 'solar_wind_exposure':
            st.caption('Modeled relative exposure: fixed 0–1 color scale; 1 = equatorial farside reference. Shielded orbit fraction f=0.25. No measured particle flux, terrain correction, or He-3 estimate.')
        elif field == 'prospectivity_index':
            st.caption('Prospectivity colors use the full survey range. Transparent cells have unavailable inputs. The index has no fixed maximum and is not a concentration or probability.')
        elif len(region) and field!='cluster':
            st.caption(f'Visible color range: {region[field].min():.3f} to {region[field].max():.3f} '+({'tio2':'wt%','omat':'OMAT'}[field]))
        
        # Show an explicit empty-result message or offer the ranked table, CSV
        # with source links, and JSON containing the query and provenance.
        if result.empty: st.info(explain(result,p))
        else:
            # Keep all three inputs alongside labels for traceable exports.
            # Show the terrain group once; retain modeling metadata in the underlying data.
            st.subheader('Ranked candidates')
            columns=['site_id','prospectivity_index','latitude','longitude','tio2','omat','solar_wind_exposure','cluster']
            table=result[columns].rename(columns={'site_id':'Site','prospectivity_index':'Prospectivity index','latitude':'Latitude (°N)','longitude':'Longitude (°E)','tio2':'TiO₂ (wt%)','omat':'OMAT','solar_wind_exposure':'Exposure F (0–1)','cluster':'Terrain group'}).round(3)
            table.insert(0,'Rank',range(1,len(table)+1))
            st.dataframe(table,hide_index=True,width='stretch')
            st.caption('Rows match the numbered map markers. Terrain groups describe similarity and do not affect rank. Download the shortlist for full precision and source provenance.')
            st.download_button('Download shortlist (CSV)',result.assign(ranking_priority=p['priority'],prospectivity_model_source=PROSPECTIVITY_MODEL['source'],prospectivity_model_version=PROSPECTIVITY_MODEL['version'],prospectivity_formula=PROSPECTIVITY_MODEL['equation'],prospectivity_shielded_fraction=PROSPECTIVITY_MODEL['shielded_fraction'],tio2_source=SOURCE_PAGES['tio2'],omat_source=SOURCE_PAGES['omat'],exposure_model_source=EXPOSURE_MODEL['source'],exposure_model_version=EXPOSURE_MODEL['version'],exposure_shielded_fraction=EXPOSURE_MODEL['shielded_fraction']).to_csv(index=False),'lunar-shortlist.csv','text/csv')
            st.download_button('Download query & provenance',json.dumps({'plan':p,'provenance':st.session_state.provenance,'exposure_model':EXPOSURE_MODEL,'prospectivity_model':PROSPECTIVITY_MODEL,'terrain_model':'K-means','terrain_diagnostics':active_data.attrs['terrain_diagnostics']},indent=2,default=str),'provenance.json','application/json')

# The Methods page explains the pipeline, cluster diagnostics, heuristic
# ranking, source limitations, provenance, and local-model setup.
else:
    st.subheader('A prospecting aid, with evidence in view')
    st.write('Designed for exploratory analysts comparing potential lunar prospecting regions. A successful interaction produces a traceable shortlist, not a mining or landing authorization.')
    st.markdown('### How the pieces fit')
    st.code('Question → LLM JSON plan → validation → raster sample retrieval\n                                           ↓\nPublisher rasters → common lunar grid → standardization → K-means terrain groups\n                                           ↓\n                     proxy ranking → Leafmap + table + explanation')
    st.markdown('### K-means terrain groups')
    st.write(f'K-means fits {TERRAIN_GROUPS} groups using standardized TiO₂, OMAT, and modeled solar-wind exposure, with ten starts and seed 530. Coordinates are not separate inputs, but exposure introduces geographic structure. Group IDs are arbitrary statistical labels, not established terrain classes or helium-3 levels.')
    if st.session_state.data is None:
        st.info('Open Explore to load samples and fit terrain groups.')
    else:
        data = st.session_state.data
        report = data.attrs['terrain_diagnostics']
        value = report['kmeans_silhouette']
        st.metric('K-means silhouette', 'Unavailable' if value is None else f'{value:.3f}')
        st.caption(f"Evaluated on {report['silhouette_samples']:,} samples. Higher silhouette indicates stronger distance separation, not better helium-3 prediction. Standardization gives each nonconstant input unit variance; it is not a reliability weighting.")
        # Physical-unit means help interpret arbitrary groups using the two
        # measured proxies and the modeled geographic exposure index.
        profile=data.groupby('cluster').agg(samples=('site_id','count'),mean_tio2=('tio2','mean'),mean_omat=('omat','mean'),mean_exposure=('solar_wind_exposure','mean')).reset_index()
        st.dataframe(profile.round(3),hide_index=True)
        # Both projections use the same repeatable subset. Neither 2D view
        # shows the entire three-dimensional distance space used by K-means.
        chart_data=data.sample(n=min(2000,len(data)),random_state=530)
        colors=['#70e1c4','#f5b86b','#9898f0','#eb83ae','#61b5f4','#e6dc70']
        panels=st.columns(2)
        for panel,field,title in zip(panels,['omat','solar_wind_exposure'],['Optical maturity (OMAT)','Modeled exposure (0–1)']):
            with panel:
                # Use the current width API: 'stretch' fills this column, keeping
                # both plots responsive without deprecated use_container_width.
                st.altair_chart(alt.Chart(chart_data).mark_circle(size=25,opacity=.55).encode(
                    x=alt.X('tio2:Q',title='TiO₂ (wt%)'),
                    y=alt.Y(field+':Q',title=title),
                    color=alt.Color('cluster:N',title='Terrain group',scale=alt.Scale(domain=[str(i) for i in range(report['groups'])],range=colors)),
                    tooltip=['site_id','tio2','omat','solar_wind_exposure','cluster']).properties(height=280),width='stretch')
        st.download_button('Download terrain assignments (CSV)',data.to_csv(index=False),'terrain-assignments.csv','text/csv')
        st.download_button('Download terrain settings (JSON)',json.dumps({'terrain_diagnostics':report,'prospectivity_model':PROSPECTIVITY_MODEL,'source_provenance':st.session_state.provenance},indent=2,default=str),'terrain-settings.json','application/json')
    st.markdown('### Ranking and limitations')
    st.write('Prospectivity = TiO₂ (wt%) × F / OMAT, using Fa & Jin (2007), Eqs. 1 and 5. F is normalized to the equatorial farside, with 25% orbital shielding. This is a relative index, not ppb, a probability or a 0–100 score. Small positive OMAT can dominate. WAC/Kaguya inputs have not been recalibrated against independent helium-3 measurements. Terrain groups do not enter the formula.')
    st.write('WAC abundance values below 2 wt% are below the product detection limit; values above 15 wt% are excluded. OMAT outside 0–1 is excluded as a prototype quality check. Literature prospectivity additionally requires TiO₂ >= 2 wt% and OMAT > 0; excluded values remain unavailable, with no denominator clipping. Verify product-specific calibration and masks. Grid sampling can miss small high-value regions; nearby shortlist rows are not independent deposits.')
    # Keep model provenance distinct from receipts for downloaded measurements.
    st.markdown('### Modeled relative solar-wind exposure')
    st.write('Fa & Jin (2007), Eq. 1: integrate geographic incidence outside an assumed fully shielded 25% of the lunar orbit, then normalize to the equatorial farside maximum. Longitude 0° is the sub-Earth meridian. This shared exposure value is used by the map, prospectivity index and terrain grouping. It is not measured particle flux or accumulated dose; terrain, local magnetic shielding, soil age, retention and saturation are not modeled.')
    st.markdown('[Model reference: Fa & Jin (2007), Eqs. 1 and 5](https://doi.org/10.1016/j.icarus.2007.03.014)')
    with st.expander('Exposure model assumptions & provenance'):
        st.json({'exposure':EXPOSURE_MODEL,'prospectivity':PROSPECTIVITY_MODEL})
    st.markdown('### Product decisions')
    st.write('Feedback: the outputs and layout were confusing, with a suggestion to separate map and chat. The Map & shortlist tab now focuses on ranked results; Ask MoonScout contains the conversation. Both share the same filters and candidates. One ranking formula, a numbered table, and exposure values consistent with the map reduce competing interpretations. Follow-up usability testing is still needed.')
    st.caption('Development disclosure: much of the implementation was created with assistance from Codex.')
    with st.expander('Loaded source provenance'):
        st.json(st.session_state.provenance)
    st.caption('OMAT uses the publisher-provided 4 ppd scientific overview of the linked 512 ppd product. The map samples every 2 degrees and cannot identify local maxima at full raster resolution. Credit: JAXA/SELENE; Lemelin et al. (2016).')
    st.markdown('### Sources & setup')
    st.markdown('- [LROC WAC TiO₂ product and calibration](https://data.lroc.im-ldi.com/lroc/view_rdr/WAC_TIO2)\n- [USGS Kaguya OMAT product](https://astrogeology.usgs.gov/search/map/kaguya_lunar_multiband_imager_mi_derived_optical_maturity_omat_50n50s_512ppd_59mpp)\n- [Leafmap Streamlit integration](https://leafmap.org/foliumap/)\n- [Gemini generateContent API](https://ai.google.dev/api/generate-content)')
    st.info('Questions use the Gemini generateContent API; there is no offline parser. The question and current plan are sent to Gemini. Candidate comparisons, ranking explanations, terrain profiles, region comparisons, coverage reports, and session recaps use deterministic code and real raster samples. Live-model evaluation and real-product calibration validation remain follow-up work.')
