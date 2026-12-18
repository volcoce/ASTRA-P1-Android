(async () => {
  'use strict';
  // Interface locale; toutes les coordonnées, les transits et le journal sont propres à l'utilisateur.
  const E = window.ASTRA_ENGINE;
  const $ = id => document.getElementById(id);
  // The native Activity already reserves system-bar insets for the WebView.
  // Browsers continue using CSS safe areas, without double-padding Android.
  const nativeShell=Boolean(window.ASTRA_NATIVE_UI)||window.location.origin==='https://appassets.androidplatform.net';
  if(nativeShell)document.documentElement.classList.add('astra-native-webview');
  const safe = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const pad = n => String(n).padStart(2, '0');
  const isoDay = date => `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
  const detectedZone = (() => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'; } catch { return 'UTC'; } })();
  const moodSymbols = ['','☹','◔','◯','◕','☺'];
  const themes = {relations:'Relations',travail:'Travail',sante:'Bien-être',creation:'Créativité',repos:'Repos',autre:'Autre'};
  const planets = E.BODY_FR;
  const aspects = {Conjonction:'☌',Sextile:'⚹',Carré:'□',Trigone:'△',Opposition:'☍'};

  // Angle = geometrical relation, never a physical alteration of either planet.
  // Keep this short reading in one place for natal, daily and transit details.
  // Explain only the selected combination: no 725-item lookup table in the UI.
  function angleReading(body,natal,aspectName,{transit=false,delta=null,allowedOrb=null,summary=false}={}){
    let reading;
    try{reading=E.describeAspectPair(body,natal,aspectName,{context:transit?'transit':'natal'});}
    catch{return '';}
    const first=E.PLANET_ROLES?.[body],second=E.PLANET_ROLES?.[natal];
    if(!first||!second)return '';
    const deviation=Number.isFinite(delta)&&delta>=0?
      '<p class="astra-angle-measure"><b>Précision de l’aspect</b> · écart à l’angle exact : '+safe(E.formatOrbExact(delta))+
      (Number.isFinite(allowedOrb)&&allowedOrb>0?' · orbe admis : '+safe(E.formatOrbExact(allowedOrb)):'')+
      '. Plus cet écart est proche de 0°, plus l’aspect est géométriquement exact.</p>':'';
    return '<div class="astra-angle-reading">'+
      '<p class="astra-angle-intro"><strong>'+safe(aspectName)+' · '+reading.angle+'°</strong></p>'+
      (summary?'<p>'+safe(reading.summary)+'</p>':'')+
      '<dl class="astra-angle-roles"><div><dt>'+safe(first.name)+(transit?' (en transit)':'')+'</dt><dd>'+safe(transit?first.moving:first.focus)+'</dd></div>'+
      '<div><dt>'+safe(second.name)+(transit?' (natal)':'')+'</dt><dd>'+safe(transit?second.natal:second.focus)+'</dd></div></dl>'+
      '<p class="astra-angle-context">'+safe(reading.interaction)+'</p>'+deviation+
      '</div>';
  }
  const filtersMap = {all:'Tous',exact:'Aspects exacts',slow:'Transits lents',fast:'Transits rapides',moon:'Phases lunaires',station:'Stations'};
  const slowPlanets = new Set(['Jupiter','Saturn','Uranus','Neptune','Pluto']);

  const localState = createAstraLocalState({
    today: () => isoDay(new Date()),
    validateProfile: profile => E.validateProfile(profile),
    validRouteDay, themes, filtersMap
  });
  const {calendarColors} = localState;
  let state, storageStopped=false;
  const nativePort=window.ASTRA_NATIVE_STORAGE;
  function storageError(current) {
    if(storageStopped)return;
    storageStopped=true;
    const dialog=document.createElement('dialog');
    dialog.setAttribute('aria-label','Récupération du stockage');
    const heading=document.createElement('h2');
    heading.textContent='Stockage indisponible';
    const message=document.createElement('p');
    message.textContent='ASTRA a arrêté les écritures. Les données non confirmées peuvent ne pas être enregistrées. Aucun retour automatique au stockage en clair.';
    dialog.append(heading,message);
    let recovery=null;
    try{recovery=current?localState.exportBackup(current):localStorage.getItem('astra-public-v1');}catch{}
    if(recovery!==null){
      const backup=document.createElement('button');
      backup.type='button';backup.textContent='Exporter une copie de récupération (JSON non chiffré)';
      if(!current){const warning=document.createElement('p');warning.textContent='Cette ancienne copie en clair peut être obsolète.';dialog.append(warning);}
      backup.addEventListener('click',()=>{
        const url=URL.createObjectURL(new Blob([recovery],{type:'application/json'}));
        const link=document.createElement('a');link.href=url;link.download='ASTRA-recuperation.json';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),1500);
      });
      dialog.append(backup);
    }
    const reload=document.createElement('button');reload.type='button';reload.textContent='Relire le stockage';
    reload.addEventListener('click',()=>{if(confirm('Les modifications non confirmées pourraient être perdues. Relire le stockage ?'))window.location.reload();});
    dialog.append(reload);
    dialog.addEventListener('cancel',event=>event.preventDefault());
    document.body.append(dialog);
    dialog.showModal();
    window.ASTRA_HANDLE_BACK=()=>true;
  }
  function migrationPending(){
    storageStopped=true;
    const dialog=document.createElement('dialog');
    dialog.setAttribute('aria-label','Migration du stockage en attente');
    const heading=document.createElement('h2');
    heading.textContent='Redémarrage requis';
    const message=document.createElement('p');
    message.textContent='La copie chiffrée est enregistrée. Pour terminer la vérification, il faut arrêter entièrement ASTRA puis la rouvrir. Revenir à l’accueil ou balayer l’application ne suffit pas toujours.';
    const steps=document.createElement('p');
    steps.textContent='Dans les informations de cette application, choisis « Forcer l’arrêt » et confirme. Rouvre ensuite ASTRA depuis son icône. Ne choisis jamais « Effacer les données » ni « Désinstaller ». Si ce message revient, répète l’arrêt. Les écritures restent bloquées jusque-là.';
    dialog.append(heading,message,steps);
    if(window.ASTRA_NATIVE_RESTART?.postMessage){
      const settings=document.createElement('button');
      settings.type='button';settings.id='astraMigrationRestartSettings';
      settings.textContent='Ouvrir les paramètres Android';
      settings.addEventListener('click',()=>window.ASTRA_NATIVE_RESTART.postMessage('open-app-settings'));
      dialog.append(settings);
    }else{
      const manual=document.createElement('p');
      manual.textContent='Ouvre les paramètres Android, puis Applications et les informations de cette application.';
      dialog.append(manual);
    }
    dialog.addEventListener('cancel',event=>event.preventDefault());
    document.body.append(dialog);
    dialog.showModal();
    window.ASTRA_HANDLE_BACK=()=>true;
  }
  try{
    if(window.ASTRA_ENCRYPTED_REQUIRED===true||nativePort){
      if(!nativePort)throw Error('Native storage unavailable');
      if(window.ASTRA_STORAGE_READY!==true)await new Promise((resolve,reject)=>{
        const ready=()=>{clearTimeout(timer);resolve();};
        const timer=setTimeout(()=>{window.removeEventListener('astra-storage-ready',ready);reject(Error('Native storage unavailable'));},15000);
        window.addEventListener('astra-storage-ready',ready,{once:true});
      });
      state=await localState.openEncrypted(createAstraNativeStorageClient(nativePort));
    }else state=localState.load();
  }catch(error){if(error?.code==='migration-pending')migrationPending();else storageError(null);return;}
  // Theme preference is a user setting; the resolved theme follows OS changes.
  const colorSchemeQuery=window.matchMedia?.('(prefers-color-scheme: dark)');
  function applyAppearance(){
    const resolved=state.appearance==='system'?(colorSchemeQuery?.matches?'dark':'light'):state.appearance;
    document.documentElement.dataset.astraTheme=resolved;
    document.documentElement.style.colorScheme=resolved;
    document.querySelector('meta[name="theme-color"]')?.setAttribute(
      'content',resolved==='dark'?'#101F2A':'#F8EFD5');
    // System icons track the actual background shown behind transparent bars.
    // The bridge is absent in browsers, so the web preview remains unchanged.
    window.ASTRA_NATIVE_UI?.postMessage?.(resolved==='dark'?'dark':'light');
  }
  function applyElementPalette(){
    document.documentElement.dataset.astraPalette=state.elementPalette;
  }
  applyAppearance();
  applyElementPalette();
  colorSchemeQuery?.addEventListener?.('change',()=>{
    if(state.appearance==='system')applyAppearance();
  });
  // Opt-in, in-memory diagnostics. No birth data, journal text or network telemetry.
  let diagnosticsEnabled=false;
  const performanceSamples=new Map();
  const perfClock=()=>window.performance?.now?.()??Date.now();
  function recordPerformance(label,elapsed){
    if(!diagnosticsEnabled||!Number.isFinite(elapsed)||elapsed<0)return;
    const samples=performanceSamples.get(label)||[];
    samples.push(Math.round(elapsed*10)/10);
    if(samples.length>60)samples.shift();
    performanceSamples.set(label,samples);
  }
  function performanceReport(){
    return [...performanceSamples].map(([label,samples])=>{
      const ordered=[...samples].sort((a,b)=>a-b);
      const mean=samples.reduce((sum,n)=>sum+n,0)/samples.length;
      return {label,count:samples.length,mean:Math.round(mean*10)/10,
        p95:ordered[Math.ceil(ordered.length*.95)-1],max:ordered[ordered.length-1]};
    });
  }
  // Opt-in frame interval probe: rAF cadence during the settle animation.
  // This is a JS scheduling proxy, not a measurement of compositor/GPU FPS.
  function observeSwipeFrames(animation){
    if(!diagnosticsEnabled||!animation?.finished||!window.requestAnimationFrame)return;
    let active=true,frameId=null,previous=null,count=0;
    const stop=()=>{active=false;if(frameId!==null)window.cancelAnimationFrame(frameId);};
    const tick=timestamp=>{
      frameId=null;
      if(!active||!diagnosticsEnabled||document.hidden||count>=120){stop();return;}
      if(previous!==null&&timestamp>previous){
        recordPerformance('Swipe · intervalle de frame',timestamp-previous);
        count++;
      }
      previous=timestamp;frameId=window.requestAnimationFrame(tick);
    };
    animation.finished.then(stop,stop);
    frameId=window.requestAnimationFrame(tick);
  }
  let activeTab = 'today';
  let pendingDayFocus = null;
  let pendingPageFocus = false;
  // UX: viewing one's sky is the default. Editing and technical tools are separate destinations.
  let profileScreen = 'overview';
  let exploreSection = 'planets';
  let aspectMatrixOpen = false;
  let settingsPreviewOpen = false;
  let settingsAdvancedOpen = false;
  let globalSettingsSection='astrology';
  // Temporary view state; never saved with birth information.
  let selected = isoDay(new Date());
  let month = new Date(new Date().getFullYear(),new Date().getMonth(),1);
  let calendarSheet=false;
  let personalEditor=null; // 'new' or a saved event ID
  const personalDrafts=new Map();
  const personalDraftKey=()=>personalEditor===null?null:personalEditor==='new'?'new:'+selected:personalEditor;
  function capturePersonalDraft(){
    const key=personalDraftKey();
    if(!key||!$('personalEventForm'))return;
    personalDrafts.set(key,{title:$('personalTitle').value,start:$('personalStart').value,end:$('personalEnd').value,
      allDay:$('personalAllDay').checked,startTime:$('personalStartTime').value,endTime:$('personalEndTime').value,
      color:$('personalColor').value,note:$('personalNote').value});
  }

  // Browser-only deep links. The Android shell keeps its native back handler.
  const webRouting = !nativeShell &&
    ['http:','https:'].includes(window.location.protocol) &&
    typeof window.history?.pushState === 'function';
  const routeTabs = new Set(['today','month','calendar','journal','profile']);
  const routeScreens = new Set(['overview','explore','compare','settings']);
  function validRouteDay(value){
    if(!/^\d{4}-\d{2}-\d{2}$/.test(value||'')||+value.slice(0,4)<1900||+value.slice(0,4)>2100)return false;
    const date=new Date(value+'T12:00:00Z');
    return Number.isFinite(date.getTime())&&date.toISOString().slice(0,10)===value;
  }
  function validRouteMonth(value){
    return /^\d{4}-(0[1-9]|1[0-2])$/.test(value||'') && +value.slice(0,4)>=1900 && +value.slice(0,4)<=2100;
  }
  function readBrowserRoute(){
    if(!webRouting||!window.location.hash.startsWith('#/'))return null;
    const parts=window.location.hash.slice(2).split('/');
    if(parts.length>2||!routeTabs.has(parts[0]))return null;
    const [tab,argument]=parts;
    if(tab==='profile'){
      if(argument&&!routeScreens.has(argument))return null;
      return {tab,screen:argument||'overview'};
    }
    if(tab==='month'){
      if(argument&&!validRouteMonth(argument))return null;
      return {tab:'calendar',day:argument?argument+'-01':isoDay(new Date())};
    }
    if(argument&&!validRouteDay(argument))return null;
    return {tab,day:argument||null};
  }
  function currentBrowserHash(){
    if(activeTab==='profile')return '#/profile'+(profileScreen==='overview'?'':'/'+profileScreen);
    if(activeTab==='calendar'||activeTab==='journal')return '#/'+activeTab+'/'+selected;
    return '#/today'+(selected===isoDay(new Date())?'':'/'+selected);
  }
  function writeBrowserRoute(method='push'){
    if(!webRouting)return;
    const hash=currentBrowserHash();
    if(window.location.hash===hash)return;
    window.history[method==='replace'?'replaceState':'pushState'](null,'',hash);
  }
  // In-memory positions belong to logical routes, not detached DOM nodes.
  // Limit the map so browsing many dates does not retain unbounded state.
  const routeScrollPositions=new Map();
  let pendingRouteScroll=null;
  function routeScrollKey(){
    return activeTab==='profile'?'profile/'+profileScreen:activeTab+'/'+selected;
  }
  function rememberRouteScroll(){
    const key=routeScrollKey();
    // A loading placeholder can temporarily clamp the scroll position.
    const top=pendingRouteScroll?.key===key?pendingRouteScroll.top:window.scrollY;
    routeScrollPositions.delete(key);routeScrollPositions.set(key,top);
    if(routeScrollPositions.size>64)routeScrollPositions.delete(routeScrollPositions.keys().next().value);
  }
  function requestRouteScroll(){
    const key=routeScrollKey();
    pendingRouteScroll={key,top:routeScrollPositions.get(key)||0};
  }
  function restoreRouteScroll(){
    if(!pendingRouteScroll)return;
    const {key,top}=pendingRouteScroll;
    if(key!==routeScrollKey()){pendingRouteScroll=null;return;}
    window.scrollTo({top,behavior:'instant'});
    if(!busy)pendingRouteScroll=null;
  }
  if(webRouting&&'scrollRestoration' in window.history)window.history.scrollRestoration='manual';
  function applyBrowserRoute(route,{focus=true}={}){
    if(!route)return;
    captureBirthForm();
    rememberRouteScroll();
    const originDay=selected;
    const beforeMonth=month.getFullYear()+'-'+month.getMonth();
    if(route.day){
      selected=route.day;
      const [y,m]=selected.split('-').map(Number);
      month=new Date(y,m-1,1);
    }else if(route.tab==='today'){
      selected=isoDay(new Date());
      const [y,m]=selected.split('-').map(Number);
      month=new Date(y,m-1,1);
    }
    if(route.tab==='journal'&&activeTab!=='journal')journalOrigin={tab:activeTab==='calendar'?'calendar':'today',day:originDay};
    activeTab=route.tab;
    if(activeTab==='profile'){
      profileScreen=state.profile?route.screen:'settings';
    }
    natalSelection=null;openDetail=null;pendingDayFocus=null;
    calendarSheet=false;personalEditor=null;calendarInterval=null;todayExpanded=false;
    pendingPageFocus=focus;
    requestRouteScroll();
    const afterMonth=month.getFullYear()+'-'+month.getMonth();
    if(!result||afterMonth!==beforeMonth)refresh();
    else render();
    writeBrowserRoute('replace');
  }
  // The home feed is a glanceable overview, with detail revealed on request.
  let todayExpanded = false;
  let journalOrigin=null;
  let calendarInterval = null; // Only shown when a multi-day event bar is selected.
  let transitRange='all';
  let result = null, error='', busy=false, calcToken=0, openDetail=null, journalDraft=null, journalDraftDate='', searchTerm='';
  // Non-persisted form state. Only a selected city can supply coordinates/timezone.
  let birthDraft=null;
  let placeSearch={options:[],selected:null,loading:false,error:'',needFold:false,requestId:0,open:false,active:-1};
  let birthValidation=null;
  const validationAttrs=(field,error)=>error?.field===field?
    ' aria-invalid="true"'+(field==='birthCity'?'':
      ' aria-describedby="'+field+'Error"'):'';
  const validationMessage=(field,error)=>error?.field===field?
    '<p id="'+field+'Error" class="form-field-error" role="alert">'+safe(error.message)+'</p>':'';
  function showValidationError(scope,field,message){
    birthValidation={field,message};
    render();
    $(field)?.focus({preventScroll:false});
  }
  function clearValidationError(field){
    if(birthValidation?.field===field)birthValidation=null;
    const control=$(field);
    control?.removeAttribute('aria-invalid');
    control?.removeAttribute('aria-describedby');
    $(field+'Error')?.remove();
  }
  function draft() {
    if(!birthDraft){
      const p=state.profile||{};
      birthDraft={date:p.date||'',time:p.time||'',timeKnown:p.timeKnown!==false,city:p.place?.label||'',fold:p.fold??null};
      placeSearch.selected=p.place ? E.normalizePlace({...p.place,latitude:p.latitude,longitude:p.longitude,timezone:p.timezone}) : null;
    }
    return birthDraft;
  }
  function captureBirthForm() {
    const d=draft();
    if($('birthDate'))d.date=$('birthDate').value;
    if($('birthTime'))d.time=$('birthTime').value;
    if($('unknownBirthTime'))d.timeKnown=!$('unknownBirthTime').checked;
    if($('birthCity'))d.city=$('birthCity').value;
    if($('fold'))d.fold=$('fold').value===''?null:Number($('fold').value);
  }
  // Presets don't claim any coordinates: every selection resolves through the
  // existing geocoding provider, which supplies verified timezone information.
  const cityPresets=['Paris','Lyon','Marseille','Toulouse','Bordeaux','Lille','Nantes','Nice'];
  const cityTimers={birth:null};
  const cityControllers={birth:null};
  const cityState=()=>placeSearch;
  const cityInputId=()=>'birthCity';
  const cityText=()=>draft().city;
  const citySelected=()=>placeSearch.selected;
  function cancelCityLookup(kind){
    const state=cityState(kind);
    state.requestId++;
    if(cityTimers[kind]!==null){clearTimeout(cityTimers[kind]);cityTimers[kind]=null;}
    cityControllers[kind]?.abort();cityControllers[kind]=null;
  }
  function renderCityMenu(kind){
    const input=$(cityInputId(kind)),list=$(cityInputId(kind)+'Options'),status=$(cityInputId(kind)+'Status');
    if(!input||!list||!status)return;
    const state=cityState(kind),q=cityText(kind).trim();
    const presetMode=state.open&&(!q||citySelected(kind)?.label===cityText(kind));
    const options=presetMode?cityPresets:state.options;
    const visible=state.open&&options.length>0;
    list.hidden=!visible;
    list.innerHTML=!visible?'':options.map((place,index)=>{
      const title=presetMode?place:place.name;
      const subtitle=presetMode?'Ville fréquemment recherchée':[place.admin1,place.country].filter(Boolean).join(' · ');
      return '<button type="button" role="option" id="'+cityInputId(kind)+'Option'+index+
        '" class="astra-city-option" data-city-kind="'+kind+'" '+
        (presetMode?'data-city-preset="'+safe(place)+'"':'data-city-choice="'+index+'"')+
        ' aria-selected="'+(index===state.active)+'" tabindex="-1">'+
        '<strong>'+safe(title)+'</strong><span>'+safe(subtitle)+'</span></button>';
    }).join('');
    input.setAttribute('aria-expanded',String(visible));
    if(visible&&state.active>=0&&state.active<options.length){
      input.setAttribute('aria-activedescendant',cityInputId(kind)+'Option'+state.active);
    }else input.removeAttribute('aria-activedescendant');
    if(!state.open||citySelected(kind)?.label===cityText(kind)){status.textContent='';return;}
    if(state.loading)status.textContent='Recherche des villes…';
    else if(state.error)status.textContent=state.error;
    else if(presetMode)status.textContent='Choisis une ville proposée ou commence à taper.';
    else if(q.length<3)status.textContent='Saisis au moins trois lettres pour afficher des résultats.';
    else if(options.length)status.textContent=options.length+' '+(options.length===1?'ville trouvée.':'villes trouvées.');
    else status.textContent='Aucune ville trouvée. Précise le nom ou la région.';
  }
  async function runCityLookup(kind,query,requestId){
    const state=cityState(kind),controller=new AbortController();
    cityControllers[kind]=controller;
    const timeout=setTimeout(()=>controller.abort(),10000);
    try{
      const places=await E.searchCities(query,{signal:controller.signal});
      if(state.requestId!==requestId||cityText(kind).trim()!==query)return;
      state.options=places;state.error='';state.active=-1;
    }catch(error){
      if(state.requestId!==requestId)return;
      state.error=controller.signal.aborted?'Recherche trop longue. Réessaie.':
        error?.message||'Recherche de ville indisponible.';
      state.options=[];
    }finally{
      clearTimeout(timeout);
      if(cityControllers[kind]===controller)cityControllers[kind]=null;
      if(state.requestId===requestId){state.loading=false;renderCityMenu(kind);}
    }
  }
  function queueCityLookup(kind,immediate=false){
    const state=cityState(kind),q=cityText(kind).trim();
    cancelCityLookup(kind);
    state.options=[];state.error='';state.active=-1;state.open=true;
    state.loading=q.length>=3;
    renderCityMenu(kind);
    if(q.length<3)return;
    const requestId=state.requestId;
    cityTimers[kind]=setTimeout(()=>{
      cityTimers[kind]=null;
      runCityLookup(kind,q,requestId);
    },immediate?0:280);
  }
  function chooseCity(kind,place){
    if(!place)return;
    captureBirthForm();
    const state=cityState(kind);
    cancelCityLookup(kind);
    state.options=[];state.error='';state.loading=false;state.open=false;state.active=-1;
    birthValidation=null;state.selected=place;state.needFold=false;
    birthDraft.fold=null;birthDraft.city=place.label;
    render();
    $(cityInputId(kind))?.focus({preventScroll:true});
  }
  function chooseCityPreset(kind,name){
    if(!cityPresets.includes(name))return;
    captureBirthForm();birthValidation=null;
    placeSearch.selected=null;placeSearch.needFold=false;
    birthDraft.fold=null;birthDraft.city=name;
    const input=$(cityInputId(kind));
    if(input){input.value=name;input.focus({preventScroll:true});}
    queueCityLookup(kind,true);
  }
  function moveCityActive(kind,delta){
    const state=cityState(kind);
    if(!state.open){state.open=true;renderCityMenu(kind);}
    const count=cityText(kind).trim()&&citySelected(kind)?.label!==cityText(kind)?
      state.options.length:cityPresets.length;
    if(!count)return;
    state.active=state.active<0?(delta>0?0:count-1):(state.active+delta+count)%count;
    renderCityMenu(kind);
    $(cityInputId(kind)+'Option'+state.active)?.scrollIntoView({block:'nearest'});
  }
  function offsetDescription(d,place) {
    if(!d.date)return 'Choisis aussi la date de naissance.';
    if(d.timeKnown===false)return 'Heure inconnue : midi local utilisé uniquement comme référence de calcul. Ascendant et maisons masqués.';
    if(!d.time)return 'Choisis aussi ton heure de naissance.';
    try{
      const utc=E.localToUtc(d.date,d.time,place.timezone,d.fold);
      const [y,m,day]=d.date.split('-').map(Number),[hour,minute]=d.time.split(':').map(Number);
      const minutes=Math.round((Date.UTC(y,m-1,day,hour,minute)-utc.getTime())/60000);
      const sign=minutes>=0?'+':'−',v=Math.abs(minutes);
      return `Fuseau ${place.timezone} · UTC${sign}${pad(Math.floor(v/60))}:${pad(v%60)} à cette date · ${utc.toISOString().slice(0,16).replace('T',' ')} UTC`;
    }catch(err){return err?.message||'Heure locale à vérifier';}
  }
  const cache = new Map();
  const natalCache = new Map(); // Four immutable natal charts at most.
  let renderedEvents = [];
  const persist = (message) => {
    try{
      const result=localState.save(state);
      if(result&&typeof result.then==='function'){
        return result.then(()=>{if(message&&!storageStopped)show(message);return true;},()=>{storageError(state);return false;});
      }
      if(message)show(message);
      return true;
    }catch(error){
      if(!localState.encrypted())throw error;
      storageError(state);return false;
    }
  };
  async function replacePersistedState(next, clear=false){
    if(!localState.encrypted()){
      if(clear)replaceLocalState(localState.clear());
      else{replaceLocalState(next);persist();}
      return true;
    }
    const shell=document.querySelector('.app-shell'), settings=$('astraSettingsDialog');
    if(shell)shell.inert=true;
    if(settings)settings.inert=true;
    try{
      const saved=clear?await localState.clear():(await localState.save(next),next);
      replaceLocalState(saved);
      return true;
    }catch{storageError(state);return false;}
    finally{if(shell)shell.inert=false;if(settings)settings.inert=false;}
  }

  // Neither import nor reset may leave UI state from the previous profile.
  function replaceLocalState(nextState) {
    state = nextState;
    applyAppearance();
    applyElementPalette();
    diagnosticsEnabled = false;
    performanceSamples.clear();
    cache.clear();
    natalCache.clear();
    pendingMonthKey = null;
    routeScrollPositions.clear();
    pendingRouteScroll = null;
    journalDraft = null;
    personalDrafts.clear();
    birthDraft = null;
    placeSearch = {options:[],selected:null,loading:false,error:'',needFold:false,requestId:placeSearch.requestId+1,open:false,active:-1};
    openDetail = null;
  }

  const show = msg => { const t=$('toast');t.textContent=msg;t.hidden=false;setTimeout(()=>t.hidden=true,3500); };
  const dateTime = iso => new Intl.DateTimeFormat('fr-FR',{dateStyle:'short',timeStyle:'short',timeZone:state.profile?.timezone || detectedZone}).format(new Date(iso));
  const formatMoment=(iso,zone=detectedZone)=>new Intl.DateTimeFormat('fr-FR',
    {day:'numeric',month:'short',hour:'2-digit',minute:'2-digit',timeZone:zone}).format(new Date(iso));
  const displayDate = day => new Intl.DateTimeFormat('fr-FR',{weekday:'long',day:'numeric',month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(day+'T12:00:00Z'));
  const shiftDay=(day,by)=>{
    const date=new Date(day+'T12:00:00Z');
    date.setUTCDate(date.getUTCDate()+by);
    return date.toISOString().slice(0,10);
  };
  function weekStrip(){
    const utc=new Date(selected+'T12:00:00Z');
    const monday=shiftDay(selected,-((utc.getUTCDay()+6)%7));
    const last=shiftDay(monday,6),todayKey=isoDay(new Date());
    const caption=new Intl.DateTimeFormat('fr-FR',{day:'numeric',month:'short',timeZone:'UTC'});
    const dayLabel=new Intl.DateTimeFormat('fr-FR',{weekday:'short',timeZone:'UTC'});
    const startLabel=caption.format(new Date(monday+'T12:00:00Z'));
    const endLabel=caption.format(new Date(last+'T12:00:00Z'));
    return '<section class="astra-week" aria-label="Choisir un jour de la semaine">'+
      '<div class="astra-week-title">'+
      '<div class="astra-week-controls"><button type="button" class="arrow" data-week-shift="-7" aria-label="Semaine précédente">‹</button>'+
      '<span>'+safe(startLabel)+' – '+safe(endLabel)+'</span>'+
      '<button type="button" class="arrow" data-week-shift="7" aria-label="Semaine suivante">›</button></div></div>'+
      '<div class="astra-week-days">'+Array.from({length:7},(_,i)=>{
        const day=shiftDay(monday,i);
        const dt=new Date(day+'T12:00:00Z');
        return '<button type="button" class="astra-week-day'+(day===selected?' is-selected':'')+
          (day===todayKey?' is-today':'')+'" data-day="'+day+'" aria-pressed="'+(day===selected)+
          '" aria-label="'+safe(displayDate(day))+(day===todayKey?', aujourd’hui':'')+'">'+
          '<span>'+safe(dayLabel.format(dt).replace('.',''))+'</span><b>'+dt.getUTCDate()+'</b></button>';
      }).join('')+'</div></section>';
  }
  // Simple monochrome Moon icons with actual phase geometry; no color emoji
  // variance between Android WebView and desktop rendering.
  // Variant classes are namespaced: "calendar" alone would inherit the
  // entire calendar-panel CSS (padding, border, background) on each SVG.
  function moonPhaseIcon(angle,variant='cell'){
    if(!Number.isFinite(angle))return '';
    const index=Math.floor(((((angle%360)+360)%360)+22.5)/45)%8;
    const shapes=[
      '',
      'M12 3 A9 9 0 0 1 12 21 C16.5 18.8 16.5 5.2 12 3 Z',
      'M12 3 A9 9 0 0 1 12 21 L12 3 Z',
      'M12 3 A9 9 0 0 1 12 21 C8 18.8 8 5.2 12 3 Z',
      'M12 3 A9 9 0 0 1 12 21 A9 9 0 0 1 12 3 Z',
      'M12 3 A9 9 0 0 0 12 21 C16 18.8 16 5.2 12 3 Z',
      'M12 3 A9 9 0 0 0 12 21 L12 3 Z',
      'M12 3 A9 9 0 0 0 12 21 C8 18.8 8 5.2 12 3 Z'
    ];
    return '<svg class="astra-phase-graphic astra-phase-'+index+' astra-phase-variant-'+variant+
      '" viewBox="0 0 24 24" focusable="false" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">'+
      '<circle class="phase-night" cx="12" cy="12" r="9"/>'+
      (index===4?'<circle class="phase-light" cx="12" cy="12" r="9"/>':
        shapes[index]?'<path class="phase-light" d="'+shapes[index]+'"/>':'')+
      '</svg>';
  }
  function lunarLabel(angle){
    if(!Number.isFinite(angle))return 'Phase non disponible';
    const value=((angle%360)+360)%360;
    if(value<22.5||value>=337.5)return 'Nouvelle lune';
    if(value<67.5)return 'Premier croissant';
    if(value<112.5)return 'Premier quartier';
    if(value<157.5)return 'Lune gibbeuse croissante';
    if(value<202.5)return 'Pleine lune';
    if(value<247.5)return 'Lune gibbeuse décroissante';
    if(value<292.5)return 'Dernier quartier';
    return 'Dernier croissant';
  }
  const header = name => `<header class="screen-intro"><h1 tabindex="-1" class="page-title">${name}</h1></header>`;
  const status = () => busy ? '<p class="loading" role="status">Calcul astronomique à la demande…</p>' : error ? `<p class="notice" role="alert">${safe(error)}</p>` : '';
  const unconfigured = () => header('Bienvenue dans ASTRA') + '<section class="card astra-reading-card welcome-card"><div class="welcome-illustration" aria-hidden="true">☉ <span>☾</span></div><h2 class="card-title">Ton thème commence ici</h2><p>Indique ta date, ton heure et ta ville de naissance pour obtenir ta carte et ton calendrier.</p><button class="primary full" data-goto="profile">Configurer mon thème natal</button><button class="ghost full" data-goto="journal">Ouvrir mon journal sans créer de thème</button><p class="tiny">Pas de compte à créer. Tes données restent sur cet appareil.</p></section>';

  function matchesFilter(body,type) {
    const filter=state.filter;
    if(filter==='all')return true;
    if(filter==='exact'||filter==='moon'||filter==='station')return type===filter;
    if(filter==='slow')return ['active','exact'].includes(type)&&slowPlanets.has(body);
    if(filter==='fast')return ['active','exact'].includes(type)&&!slowPlanets.has(body);
    return true;
  }
  function classify(day) {
    if (!day) return {active:[],exact:[],sky:[]};
    return {active:day.active.filter(e=>matchesFilter(e.body,'active')),
      exact:day.exact.filter(e=>matchesFilter(e.body,'exact')),
      sky:day.sky.filter(e=>matchesFilter(e.body,e.type))};
  }
  const currentDay=()=>classify(result?.days?.[selected]);
  const dayEvents=day=>[...day.exact,...day.sky].sort((a,b)=>a.at.localeCompare(b.at));
  const filters=()=>`<div class="filter-wrap"><label for="eventFilter">Afficher</label><select id="eventFilter">${Object.entries(filtersMap).map(([k,v])=>`<option value="${k}" ${state.filter===k?'selected':''}>${v}</option>`).join('')}</select></div>`;
  const zodiacSignAt=longitude=>E.formatSign(longitude).replace(/^.*?°\s*/,'');
  // Daily noon: consistent with the calendar's astronomical snapshot.
  // A solar sign can change during a civil date; the ribbon says 'à midi'.
  const solarSignIndex=longitude=>Number.isFinite(longitude)?
    Math.floor((((longitude%360)+360)%360)/30):null;
  const solarDayLongitude=day=>result?.days?.[day]?.sunLongitudeAtNoon;
  // Adjacent-month dates require only a lightweight physical sky snapshot.
  // Cache by timezone and zodiac mode; the selected month's full calculation
  // remains the source for all in-month days.
  const solarAdjacentCache=new Map();
  function solarAdjacentDay(day){
    if(!state.profile||!E?.dailySky||!E?.sunSignIngress)return null;
    const key=[day,state.profile.timezone,state.mode].join('|');
    if(solarAdjacentCache.has(key))return solarAdjacentCache.get(key);
    let snapshot=null;
    try{
      const sky=E.dailySky(day,state.profile.timezone,state.mode);
      snapshot={sunLongitudeAtNoon:sky.sunLongitude,
        moonPhaseAtNoon:sky.moonPhase,
        sunIngress:E.sunSignIngress(day,state.profile.timezone,state.mode)};
    }catch{/* A missing local civil-time boundary should not hide dates. */}
    solarAdjacentCache.set(key,snapshot);
    if(solarAdjacentCache.size>90)solarAdjacentCache.delete(solarAdjacentCache.keys().next().value);
    return snapshot;
  }
  // Solar monthly statistics use local-noon signs and a 50/50 visual convention
  // on ingress days. Calendar tiles display these colours as their background.
  function solarMonthPeriods(year,monthIndex,dayCount){
    const prefix=year+'-'+pad(monthIndex+1)+'-',segments=[],indices=[];
    const halves=[],totals=Array(12).fill(0),ingresses=[];
    for(let d=1;d<=dayCount;d++){
      const day=prefix+pad(d),index=solarSignIndex(solarDayLongitude(day));
      const ingress=result?.days?.[day]?.sunIngress;
      const valid=ingress&&Number.isInteger(ingress.fromIndex)&&
        Number.isInteger(ingress.toIndex)&&ingress.fromIndex>=0&&ingress.fromIndex<12&&
        ingress.toIndex>=0&&ingress.toIndex<12&&ingress.fromIndex!==ingress.toIndex;
      indices.push(index);
      if(valid){
        // A 50/50 VISUAL convention for the civil ingress day, regardless
        // of its exact astronomical hour. Other days keep their noon sign.
        halves.push(ingress.fromIndex,ingress.toIndex);
        ingresses.push({day,...ingress});
      }else halves.push(index,index);
    }
    for(let h=0;h<halves.length;h++){
      const index=halves[h],half=h+1;
      if(index!==null)totals[index]+=.5;
      const previous=segments[segments.length-1];
      if(previous&&previous.index===index){
        previous.endHalf=half;previous.end=Math.ceil(half/2);
      }else segments.push({index,start:Math.ceil(half/2),end:Math.ceil(half/2),
        startHalf:half,endHalf:half});
    }
    const max=Math.max(...totals);
    const mostPresent=max?totals.flatMap((days,index)=>days===max?[index]:[]):[];
    return {segments,indices,totals,mostPresent,dayCount,max,ingresses};
  }
  // Exact major Moon phases on outside-month dates, using the same
  // astronomical engine as the main month. Cached across UI re-renders.
  const calendarLunationCache=new Map();
  function solarVisibleMajorPhases(days){
    const phases=new Map();
    if(!days.length||!state.profile||!E?.upcomingMoonPhases)return phases;
    const zone=state.profile.timezone;
    const key=[days[0].day,days[days.length-1].day,zone,state.mode].join('|');
    if(calendarLunationCache.has(key))return calendarLunationCache.get(key);
    const after=days[days.length-1].day;
    let cursor=new Date(Date.parse(days[0].day+'T00:00:00Z')-2*86400000);
    for(let batch=0;batch<4;batch++){
      let resultPhases;
      try{resultPhases=E.upcomingMoonPhases(cursor,zone,state.mode);}catch{break;}
      if(!Array.isArray(resultPhases)||!resultPhases.length)break;
      for(const event of resultPhases){
        if(event?.day>=days[0].day&&event.day<=after&&
          (event.name==='Nouvelle Lune'||event.name==='Pleine Lune'))
          phases.set(event.day,event.name==='Nouvelle Lune'?'new':'full');
      }
      const last=Date.parse(resultPhases[resultPhases.length-1].at);
      if(!Number.isFinite(last)||last>=Date.parse(after+'T23:59:59Z'))break;
      cursor=new Date(last+60000);
    }
    calendarLunationCache.set(key,phases);
    if(calendarLunationCache.size>10)calendarLunationCache.delete(calendarLunationCache.keys().next().value);
    return phases;
  }
  // The visible calendar is a 35/42-day range, not just the civil month.
  // A sign ingress is illustrated as two half-days; a month boundary merely
  // switches between saturated and muted fills, WITHOUT extra round corners.
  function solarVisiblePeriods(year,monthIndex,firstWeekday,weekCount){
    const first=1-firstWeekday,days=[],segments=[],ingressHalves=new Set();
    for(let i=0;i<weekCount*7;i++){
      const number=first+i,day=isoDay(new Date(year,monthIndex,number));
      const outside=number<1||number>new Date(year,monthIndex+1,0).getDate();
      const sky=outside?solarAdjacentDay(day):result?.days?.[day];
      days.push({day,outside,sky});
      const index=solarSignIndex(sky?.sunLongitudeAtNoon),ingress=sky?.sunIngress;
      const valid=ingress&&Number.isInteger(ingress.fromIndex)&&
        Number.isInteger(ingress.toIndex)&&ingress.fromIndex>=0&&ingress.fromIndex<12&&
        ingress.toIndex>=0&&ingress.toIndex<12&&ingress.fromIndex!==ingress.toIndex;
      if(valid)ingressHalves.add(i*2+2);
      const indices=valid?[ingress.fromIndex,ingress.toIndex]:[index,index];
      indices.forEach((sign,half)=>{
        const pos=i*2+half+1,last=segments[segments.length-1];
        if(last&&last.index===sign&&last.outside===outside)last.endHalf=pos;
        else segments.push({index:sign,outside,startHalf:pos,endHalf:pos});
      });
    }
    return {days,segments,ingressHalves,weekCount,majorPhases:solarVisibleMajorPhases(days)};
  }
  // Each week has fourteen equal columns. Date-cell buttons float above
  // one uninterrupted background. Splits at the month boundary stay FLAT.
  function solarCalendarBackdropWeek(year,monthIndex,firstWeekday,week,periods){
    const fromHalf=week*14+1,toHalf=fromHalf+13;
    const parts=periods.segments.filter(s=>s.endHalf>=fromHalf&&s.startHalf<=toHalf).map(s=>{
      const start=Math.max(s.startHalf,fromHalf),end=Math.min(s.endHalf,toHalf);
      const col=start-fromHalf+1,span=end-start+1;
      const element=s.index===null?'unknown':['fire','earth','air','water'][s.index%4];
      const startIngress=start===s.startHalf&&periods.ingressHalves.has(start);
      const endIngress=end===s.endHalf&&periods.ingressHalves.has(end+1);
      return '<span class="astra-solar-ribbon-segment solar-element-'+element+
        (s.outside?' is-outside-month':'')+
        (startIngress?' starts-at-ingress':'')+
        (endIngress?' ends-at-ingress':'')+
        '" style="grid-column:'+col+' / span '+span+'"></span>';
    }).join('');
    return '<div class="astra-solar-ribbon-backdrop" aria-hidden="true">'+parts+'</div>';
  }
  function solarMonthSummary(periods){
    if(!periods.mostPresent.length)
      return '<p class="astra-calendar-solar-note">☉ Signe solaire indisponible</p>';
    const names=periods.mostPresent.map(i=>zodiacNames[i]).join(' et ');
    return '<p class="astra-calendar-solar-note">☉ <span>Soleil dominant</span> <strong>'+safe(names)+'</strong></p>';
  }
  function solarCalendarExplanation(){
    return '<details class="calendar-help astra-disclosure"><summary><span>Comprendre le calendrier</span></summary>'+
      '<div class="calendar-help-body astra-disclosure-body"><p><strong>Couleurs solaires</strong> · Le ruban indique le signe du Soleil à midi. Le jour de son changement de signe est partagé visuellement en deux moitiés (50/50), quelle que soit l’heure réelle du passage. Le signe dominant est celui qui occupe la plus grande part du mois affiché.</p>'+
      '<p><strong>Icônes lunaires</strong> · Chaque disque représente la phase de la Lune à midi ; les Nouvelles Lunes et Pleines Lunes exactes sont mises en évidence.</p>'+
      '<p><strong>Repères</strong> · ✦ événements de la journée · ~ aspects en cours en l’absence d’événements · point rose : note du journal.</p>'+
      '</div></details>';
  }
  function solarDayBand(longitude){
    const index=solarSignIndex(longitude);
    const name=index===null?'Position solaire indisponible':'Soleil en '+zodiacNames[index];
    const degree=index===null?'':Math.floor((((longitude%360)+360)%360)%30)+'°';
    return '<div class="astra-solar-daily-band '+(index===null?'is-unknown':'solar-sign-'+index)+
      '" aria-label="'+safe(name+' à midi')+'"><span class="astra-solar-daily-glyph" aria-hidden="true">☉</span>'+
      '<strong>'+safe(name)+'</strong>'+(degree?'<span class="astra-solar-daily-degree">'+degree+'</span>':'')+
      '</div>';
  }
  function eventTitle(event) {
    if(event.type==='moon')return Number.isFinite(event.moonLongitude)?
      event.name+' en '+zodiacSignAt(event.moonLongitude):event.name;
    if(event.type==='station')return `${planets[event.body]} · changement de direction apparente`;
    const angle={Conjonction:0,Sextile:60,Carré:90,Trigone:120,Opposition:180}[event.aspect];
    return `${planets[event.body]} ${event.aspect.toLowerCase()} ${planets[event.natal]} · ${angle===undefined?'angle non défini':angle+'°'}`;
  }
  function eventCategory(event){
    if(event.type==='moon')return event.name==='Nouvelle Lune'?'moon-new':
      event.name==='Pleine Lune'?'moon-full':'moon-quarter';
    if(event.type==='station')return 'station';
    if(event.type==='active')return 'active';
    return 'exact-aspect';
  }
  const eventCategoryLabel=category=>({
    'moon-new':'Nouvelle Lune','moon-full':'Pleine Lune',
    'moon-quarter':'Quartier lunaire',station:'Station planétaire',
    active:'Aspect en cours',
    'exact-aspect':'Aspect exact'
  })[category]||'Événement';
  function row(event,compact=false) {
    const id=renderedEvents.push(event)-1;
    const category=eventCategory(event),isActive=event.type==='active';
    const glyph=event.type==='moon'?'☾':event.type==='station'?'℞':aspects[event.aspect]||'✧';
    const label=isActive?`Observé à midi · écart ${Number(event.delta).toFixed(2)}°${event.approximateNatal?' · natal indicatif':''}`:
      dateTime(event.at);
    // The title already says "Pleine Lune" / "Nouvelle Lune".
    // Don't repeat that same category above and below the title.
    if(compact){
      const angle={Conjonction:0,Sextile:60,Carré:90,Trigone:120,Opposition:180}[event.aspect];
      const title=eventTitle(event);
      const shortTitle=angle===undefined?title:title.replace(/ · (?:0|60|90|120|180)°$/,'');
      const meta=angle===undefined?eventCategoryLabel(category):angle+'° · Aspect exact';
      const time=new Intl.DateTimeFormat('fr-FR',{hour:'2-digit',minute:'2-digit',
        timeZone:state.profile?.timezone||detectedZone}).format(new Date(event.at));
      return `<button type="button" class="event event-button event-kind-${category} astra-event-row" data-event="${id}" aria-label="Détails : ${safe(title)}, ${safe(time)}"><span class="event-glyph" aria-hidden="true">${glyph}</span><span class="event-body"><b>${safe(shortTitle)}</b><span class="astra-event-meta">${safe(meta)}</span></span><time class="astra-event-time" datetime="${safe(event.at)}">${safe(time)}</time><span class="event-arrow" aria-hidden="true">›</span></button>`;
    }
    const kicker=event.type==='moon'?'':`<small class="event-category-label">${eventCategoryLabel(category)}</small>`;
    return `<button type="button" class="event event-button event-kind-${category}${event.type==='moon'||event.type==='station'?' sky-event':''}" data-event="${id}" aria-label="Détails : ${safe(eventTitle(event))}, ${safe(label)}"><span class="event-glyph" aria-hidden="true">${glyph}</span><span class="event-body">${kicker}<b>${safe(eventTitle(event))}</b><span class="event-sub">${safe(label)}</span></span><span class="event-arrow" aria-hidden="true">›</span></button>`;
  }
  // A short, readable event sheet. Detailed interpretation and ephemeris are
  // available by disclosure, not placed before the useful meaning.
  function detailView() {
    if(!openDetail)return '';
    let d;
    try{d=E.describeEvent(openDetail);}catch{return '';}
    const raw=openDetail,category=eventCategory(raw);
    const zone=state.profile?.timezone||detectedZone;
    const exact=raw.type!=='active'&&Boolean(raw.at);
    const timing=exact?'<time datetime="'+safe(raw.at)+'">'+safe(dateTime(raw.at))+'</time>':
      'Observation à midi · '+safe(displayDate(selected));
    const reading=raw.aspect?(()=>{
      try{return E.describeAspectPair(raw.body,raw.natal,raw.aspect,{context:'transit'});}
      catch{return null;}
    })():null;
    const first=raw.aspect?E.PLANET_ROLES?.[raw.body]:null;
    const second=raw.aspect?E.PLANET_ROLES?.[raw.natal]:null;
    const shortMeaning={
      Conjonction:'Les deux tendances se mêlent et peuvent s’amplifier.',
      Sextile:'Une occasion de faire coopérer ces tendances, à saisir activement.',
      Carré:'Une tension entre ces tendances peut demander un ajustement.',
      Trigone:'Ces tendances peuvent s’articuler plus facilement, sans résultat automatique.',
      Opposition:'Deux tendances à reconnaître et à équilibrer.'
    };
    const axis=reading?.axis||'';
    const axisTitle=axis?axis.charAt(0).toLocaleUpperCase('fr-FR')+axis.slice(1):'';
    const roleRows=reading&&first&&second?
      '<div class="astra-event-role-list" aria-label="Rôle des deux astres">'+
      '<div><span class="astra-event-role-name">'+safe(first.name)+' <small>en transit</small></span><span>'+safe(first.moving)+'</span></div>'+
      '<div><span class="astra-event-role-name">'+safe(second.name)+' <small>natal</small></span><span>'+safe(second.natal)+'</span></div></div>':'';
    const title=reading?reading.title:d.title;
    const geometry=reading?
      '<span class="astra-event-geometry" aria-label="'+safe(raw.aspect+' à '+reading.angle+' degrés')+'">'+
      safe(aspects[raw.aspect]||'✧')+' '+reading.angle+'° · '+safe(raw.aspect)+'</span>':'';
    const idea=reading?
      '<section class="astra-event-meaning detail-group"><h3>Lecture astrologique</h3>'+
      '<p class="astra-event-axis">'+safe(axisTitle)+'.</p>'+
      '<p class="astra-event-keypoint">'+safe(shortMeaning[raw.aspect]||'Un lien symbolique entre ces deux fonctions.')+'</p>'+
      roleRows+'</section>':
      '<section class="astra-event-meaning detail-group"><h3>Lecture astrologique</h3>'+
      '<p class="astra-event-keypoint">'+safe(d.interpretation)+'</p></section>';
    const more=reading?
      '<details class="astra-event-disclosure astra-disclosure"><summary>Approfondir cette interprétation</summary>'+
      '<div class="astra-event-disclosure-body astra-disclosure-body"><p>'+safe(d.interpretation)+'</p>'+
      '<p>'+safe(reading.interaction)+'</p></div></details>':'';
    const measure=raw.type==='active'&&Number.isFinite(raw.delta)?
      '<p>Écart à l’angle exact : '+safe(E.formatOrbExact(Math.abs(raw.delta)))+
      (Number.isFinite(raw.orb)?' · orbe retenu : '+safe(E.formatOrbExact(raw.orb)):'')+'</p>':'';
    const measurement=raw.type==='moon'&&Number.isFinite(raw.moonLongitude)?
      '<p>Position de la Lune : '+safe(E.formatSign(raw.moonLongitude))+'</p>':
      raw.type==='station'?'<p>Direction apparente : '+safe(raw.direction||'non disponible')+'</p>':measure;
    return '<section class="card astra-reading-card detail astra-event-detail astra-event-detail--compact event-kind-'+category+
      '" id="detailPanel" tabindex="-1" aria-label="Fiche de l’événement" aria-labelledby="detailTitle">'+
      '<div class="detail-head astra-event-compact-top"><span class="astra-event-kicker">'+safe(eventCategoryLabel(category))+
      '</span><button type="button" class="ghost close-detail" data-close="1" aria-label="Fermer les détails">Fermer ×</button></div>'+
      '<h2 class="card-title" id="detailTitle">'+safe(title)+'</h2>'+
      '<div class="astra-event-context"><span>'+timing+'</span>'+geometry+'</div>'+
      idea+more+
      '<section class="astra-event-reflection"><h3>Pour réfléchir</h3><p>'+safe(d.question)+'</p>'+
      '<button type="button" class="ghost" data-prompt="'+safe(d.question)+'">Noter dans mon journal</button></section>'+
      '<details class="astra-event-disclosure astra-disclosure astra-event-technical"><summary>Voir les données astronomiques</summary>'+
      '<div class="astra-event-disclosure-body astra-disclosure-body">'+
      '<div class="astra-event-facts"><div><span>Date et heure</span><strong>'+timing+'</strong></div>'+
      '<div><span>Référence horaire</span><strong>'+safe(zone)+' · '+(state.mode==='sidereal'?'Sidéral':'Tropical')+'</strong></div>'+
      '<div><span>Catégorie</span><strong>'+safe(eventCategoryLabel(category))+'</strong></div></div>'+
      '<p>'+safe(d.astronomy)+'</p>'+measurement+
      '</div></details></section>';
  }
  function birthTimeWarning(){
    return state.profile?.timeKnown===false?
      '<div class="natal-warning" role="status"><b>Heure de naissance inconnue</b><p>Transits personnels indicatifs à partir des positions calculées à midi local. Les aspects à la Lune natale et les instants exacts des contacts personnels sont masqués. Les stations planétaires et phases lunaires restent calculées indépendamment.</p></div>':'';
  }
  function today() {
    if(!state.profile)return unconfigured();
    // The daily summary is never affected by filters from the Calendar.
    // A missing month is loading/failed data, not a legitimate zero-event day.
    if(!result){
      return header('Ce jour')+
        weekStrip()+birthTimeWarning()+status()+
        (!busy?'<p class="astra-empty">Aucune donnée calculée pour cette journée. Reviens au calendrier ou vérifie ta carte de naissance.</p>':'');
    }
    const raw=result.days?.[selected];
    const day=raw?{active:raw.active||[],exact:raw.exact||[],sky:raw.sky||[]}:classify(null);
    const events=dayEvents(day),active=day.active;
    // Daily sky is measured at local noon, independently of the natal place.
    // Never interpolate a lunar sign from the phase angle.
    // The monthly ephemerides use the birth-profile timezone for civil-day
    // boundaries. Use the same timezone throughout the daily narrative.
    const zone=state.profile.timezone||detectedZone;
    let sky=null,moonChanges=null;
    try{sky=E.dailySky(selected,zone,state.mode);}catch{/* Position indisponible. */}
    try{moonChanges=E.moonSignChanges(selected,zone,state.mode);}catch{/* Transitions indisponibles. */}
    const moonSign=sky?zodiacSignAt(sky.moonLongitude):'indisponible';
    const moonStage=sky?lunarLabel(sky.moonPhase):'Phase indisponible';
    const atTime=at=>new Intl.DateTimeFormat('fr-FR',
      {hour:'2-digit',minute:'2-digit',timeZone:zone}).format(new Date(at));
    // Zodiac ingress and exact lunar phase are independent astronomical facts.
    // Keep the noon Moon snapshot in the hero; do not conflate it with
    // the sign at the instant of a major phase later that day.
    const lunarIngresses=(moonChanges||[]).slice().sort((a,b)=>a.at.localeCompare(b.at));
    const exactLunarPhases=day.sky.filter(event=>event.type==='moon')
      .slice().sort((a,b)=>a.at.localeCompare(b.at));
    const lunarPhaseAngles={'Nouvelle Lune':0,'Premier quartier':90,
      'Pleine Lune':180,'Dernier quartier':270};
    // The heading describes the whole civil day, unlike the icon at noon.
    const firstIngress=lunarIngresses[0];
    const moonHeading=firstIngress?
      safe(firstIngress.fromSign)+' <span class="astra-lunar-arrow" aria-hidden="true">→</span> '+
      safe(firstIngress.toSign):
      (sky?'Lune en '+safe(moonSign):'Position lunaire indisponible');
    const moonHeadingLabel=firstIngress?
      'Lune en '+firstIngress.fromSign+' puis '+firstIngress.toSign:
      (sky?'Lune en '+moonSign:'Position lunaire indisponible');
    const moonSubtitle=firstIngress?
      '☾ Lune · Changement à <time datetime="'+safe(firstIngress.at)+'">'+
        safe(atTime(firstIngress.at))+'</time>':
      (exactLunarPhases.length?'☾ Lune · Position à midi':safe(moonStage));
    const furtherIngresses=lunarIngresses.slice(1).map(entry=>
      '<p class="astra-lunar-additional-ingress">Puis '+safe(entry.fromSign)+
      ' → '+safe(entry.toSign)+' à <time datetime="'+safe(entry.at)+'">'+
      safe(atTime(entry.at))+'</time></p>').join('');
    // Only exact events are highlighted; the noon phase is never mistaken for
    // the phase/sign at the event's own instant.
    const phaseHighlights=exactLunarPhases.map(event=>{
      const major=event.name==='Pleine Lune'||event.name==='Nouvelle Lune';
      const kind=event.name==='Pleine Lune'?'is-full':
        event.name==='Nouvelle Lune'?'is-new':'is-quarter';
      return '<div class="astra-lunar-highlight '+kind+'">'+
        '<span class="astra-lunar-highlight-icon" aria-hidden="true">'+
          moonPhaseIcon(lunarPhaseAngles[event.name],'cell')+'</span>'+
        '<div class="astra-lunar-highlight-copy">'+
          '<p class="astra-lunar-highlight-kicker">'+
            (major?'ÉVÉNEMENT LUNAIRE MAJEUR':'PHASE LUNAIRE EXACTE')+'</p>'+
          '<h3 class="astra-lunar-highlight-title">'+safe(eventTitle(event))+'</h3>'+
          '<time class="astra-lunar-highlight-time" datetime="'+safe(event.at)+'">'+
            safe(atTime(event.at))+'</time>'+
        '</div>'+
      '</div>';
    }).join('');
    const entry=state.journal[selected];
    const todayKey=isoDay(new Date()),isCurrent=selected===todayKey;
    const count=events.length;
    const initialLimit=3,remaining=events.length-initialLimit;
    const displayed=todayExpanded?events:events.slice(0,initialLimit);
    return header(isCurrent?'Ce jour':'Le ciel du '+new Intl.DateTimeFormat('fr-FR',{day:'numeric',month:'long',timeZone:'UTC'}).format(new Date(selected+'T12:00:00Z')))+
      weekStrip()+(!isCurrent?'<button type="button" class="astra-back-today" data-reset-today="1">Revenir à aujourd’hui</button>':'')+birthTimeWarning()+
      '<section class="astra-day-hero" aria-label="Ciel lunaire de cette date">'+
        '<div class="astra-day-hero-copy">'+(isCurrent?'<p class="astra-hero-kicker">'+safe(displayDate(selected))+'</p>':'')+
        '<div class="astra-hero-moon"><span class="astra-hero-moon-icon" aria-hidden="true">'+moonPhaseIcon(sky?.moonPhase,'hero')+'</span>'+
        '<div class="astra-hero-moon-copy"><h2 class="astra-moon-title" aria-label="'+safe(moonHeadingLabel)+'">'+moonHeading+'</h2>'+
        '<p class="astra-moon-phase">'+moonSubtitle+'</p></div></div>'+
        '<p class="astra-sky-reference">Position à 12 h · '+safe(zone)+' · '+(state.mode==='sidereal'?'sidéral':'tropical')+'</p>'+
        furtherIngresses+phaseHighlights+
        solarDayBand(sky?.sunLongitude)+'</div>'+
      '</section>'+status()+
      '<section class="astra-feed" id="todayEvents" aria-labelledby="todayEventsTitle">'+
        '<div class="astra-event-list-card">'+
          '<div class="astra-event-list-head"><h2 id="todayEventsTitle">Événements du jour</h2>'+
          '<p>'+count+' '+(count===1?'événement':'événements')+'</p></div>'+
          '<div class="astra-event-feed astra-event-list-rows" id="todayEventsList">'+
            (displayed.map(e=>row(e,true)).join('')||'<p class="astra-empty">Aucun événement exact ce jour-là.</p>')+
          '</div>'+
          (remaining>0?'<div class="astra-event-list-footer"><button type="button" class="astra-event-list-toggle" data-today-expand="1" aria-controls="todayEventsList" aria-expanded="'+todayExpanded+'">'+
          (todayExpanded?'Réduire la liste':'Afficher les '+remaining+' autres événements')+
          '<span aria-hidden="true">'+(todayExpanded?'⌃':'⌄')+'</span></button></div>':'')+
        '</div>'+
      '</section>'+
      '<details class="astra-active-panel astra-disclosure astra-disclosure--surface"><summary><span>Aspects en cours</span><span class="astra-disclosure-count">'+day.active.length+'</span></summary>'+
        '<div class="astra-disclosure-body">'+
        '<p>Angles entre les planètes présents à midi, sans événement nécessairement exact.</p>'+
        '<div class="astra-event-feed">'+(active.map(e=>row({...e,type:'active'})).join('')||'<p class="astra-empty">Aucun aspect calculé à midi.</p>')+'</div>'+
        '</div></details>'+
      '<button type="button" class="astra-day-journal-link" data-goto="journal">'+
        '<span aria-hidden="true">✎</span> '+(entry?'Relire mes notes':'Noter cette journée')+
        '<span aria-hidden="true">›</span></button>'+
      detailView();
  }
  function monthOverview() {
    if(!state.profile||!result)return '';
    const y=month.getFullYear(),m=month.getMonth()+1;
    const monthKey=y+'-'+pad(m);
    const records=Object.entries(result.days).filter(([day])=>day.startsWith(monthKey+'-'))
      .sort(([a],[b])=>a.localeCompare(b));
    const exactEvents=records.flatMap(([day,data])=>[...(data.exact||[]),...(data.sky||[])].map(event=>({day,event})))
      .sort((a,b)=>(a.event.at||a.day).localeCompare(b.event.at||b.day));
    // Calendar month-day keys are already calculated in the birth-profile timezone.
    // Group BEFORE limiting the list: busy days must never hide the other dates.
    const eventDays=records.map(([day,data])=>({
      day,events:[...(data.exact||[]),...(data.sky||[])]
        .sort((a,b)=>(a.at||day).localeCompare(b.at||day))
    })).filter(group=>group.events.length>0);
    const daysWithEvents=eventDays.length;
    const localNowParts=Object.fromEntries(new Intl.DateTimeFormat('en-GB',{
      timeZone:state.profile.timezone||detectedZone,
      year:'numeric',month:'2-digit',day:'2-digit'
    }).formatToParts(new Date()).map(p=>[p.type,p.value]));
    const profileToday=localNowParts.year+'-'+localNowParts.month+'-'+localNowParts.day;
    const isCurrentMonth=monthKey===profileToday.slice(0,7);
    const upcomingDays=isCurrentMonth?eventDays.filter(({day})=>day>=profileToday):eventDays;
    const featuredDays=upcomingDays.slice(0,5);
    const journalDays=Object.keys(state.journal).filter(day=>day.startsWith(monthKey+'-')).length;
    const lunar=exactEvents.filter(({event})=>event.type==='moon'&&
      (event.name==='Nouvelle Lune'||event.name==='Pleine Lune'));
    const dayLabel=day=>new Intl.DateTimeFormat('fr-FR',{day:'numeric',month:'short',timeZone:'UTC'})
      .format(new Date(day+'T12:00:00Z'));
    const lunarTime=at=>at&&Number.isFinite(new Date(at).getTime())?
      new Intl.DateTimeFormat('fr-FR',{hour:'2-digit',minute:'2-digit',hourCycle:'h23',
        timeZone:state.profile.timezone||detectedZone}).format(new Date(at)).replace(':',' h '):'';
    const weekdayLabel=day=>new Intl.DateTimeFormat('fr-FR',{weekday:'short',timeZone:'UTC'})
      .format(new Date(day+'T12:00:00Z')).replace(/\.$/,'').toLocaleUpperCase('fr-FR');
    const majorMoon=events=>events.find(e=>e.type==='moon'&&
      (e.name==='Nouvelle Lune'||e.name==='Pleine Lune'));
    const dayPreview=events=>{
      const firstMoon=majorMoon(events);
      const ordered=firstMoon?[firstMoon,...events.filter(e=>e!==firstMoon)]:events;
      const titles=ordered.slice(0,2).map(e=>eventTitle(e).replace(/ · (?:0|60|90|120|180)°$/,'')+
        (e.type==='moon'&&lunarTime(e.at)?' à '+lunarTime(e.at):''));
      const hidden=events.length-titles.length;
      return titles.join(' · ')+(hidden?' · +'+hidden+' autre'+(hidden>1?'s':''):'');
    };
    return '<div class="astra-section-stack" aria-label="Synthèse mensuelle">'+
      '<section class="astra-month-section" aria-labelledby="monthMoonTitle">'+
        '<div class="astra-section-head"><h2 id="monthMoonTitle">Phases majeures</h2></div>'+
        '<div class="astra-month-phases">'+(lunar.map(({day,event})=>{
          const isNew=event.name==='Nouvelle Lune';
          const title=eventTitle(event),time=lunarTime(event.at);
          return '<button type="button" class="astra-month-phase '+(isNew?'new':'full')+
            '" data-month-open-day="'+day+'" aria-label="'+safe(title+', le '+displayDate(day)+(time?' à '+time:''))+'">'+
            '<span class="astra-month-phase-icon" aria-hidden="true">'+moonPhaseIcon(isNew?0:180,'cell')+'</span>'+
            '<span class="astra-month-phase-copy"><strong>'+safe(title)+'</strong>'+
            '<small>'+safe(dayLabel(day))+(time?' · <time datetime="'+safe(event.at)+'">'+safe(time)+'</time>':'')+
            '</small></span><span aria-hidden="true">›</span></button>';
        }).join('')||'<p class="astra-empty">Aucune Nouvelle ou Pleine Lune calculée pour ce mois.</p>')+'</div>'+
        '</section>'+
      '<section class="astra-month-section" aria-labelledby="monthEventsTitle">'+
        '<div class="astra-section-head"><h2 id="monthEventsTitle">'+
          (isCurrentMonth?'Prochains jours avec événements':'Journées du mois')+
          '</h2><span>'+upcomingDays.length+' '+(upcomingDays.length===1?'journée':'journées')+'</span></div>'+
        '<div class="astra-event-day-list">'+(featuredDays.map(({day,events})=>{
          const moon=majorMoon(events),number=Number(day.slice(-2));
          const moonSymbol=moon?(moon.name==='Nouvelle Lune'?'●':'○'):'';
          const count=events.length;
          return '<button type="button" class="astra-event-day-row" data-month-open-day="'+day+'" '+
            'aria-label="'+safe(displayDate(day)+', '+count+' événement'+(count===1?'':'s')+', voir les détails')+'">'+
            '<span class="astra-event-day-date" aria-hidden="true"><strong>'+number+'</strong><small>'+safe(weekdayLabel(day))+'</small></span>'+
            '<span class="astra-event-day-content"><span class="astra-event-day-heading"><strong>'+count+' événement'+(count===1?'':'s')+'</strong>'+
            (moon?'<span class="astra-event-day-moon" aria-label="'+safe(moon.name)+'" title="'+safe(moon.name)+'">'+moonSymbol+'</span>':'')+'</span>'+
            '<span class="astra-event-day-preview">'+safe(dayPreview(events))+'</span></span>'+
            '<span class="astra-event-day-arrow" aria-hidden="true">›</span></button>';
        }).join('')||
          '<p class="astra-empty">'+(isCurrentMonth&&daysWithEvents?
            'Plus aucune journée avec événement à venir ce mois-ci. Les dates passées restent dans le calendrier.':
            'Aucun événement exact calculé pour ce mois.')+'</p>')+'</div></section>'+
      '<section class="astra-month-hero" aria-label="Résumé des événements du mois">'+
        
        '<div class="astra-month-headline"><strong>'+exactEvents.length+'</strong>'+
        '<span>événement'+(exactEvents.length===1?'':'s')+' calculé'+(exactEvents.length===1?'':'s')+'</span></div>'+
      '</section>'+
      '<section class="astra-month-metrics" aria-label="Indicateurs mensuels">'+
        '<div><strong>'+daysWithEvents+'</strong><span>jours avec événements</span></div>'+
        '<button type="button" data-goto="journal"><strong>'+journalDays+'</strong><span>jour'+(journalDays===1?'':'s')+' noté'+(journalDays===1?'':'s')+' · ouvrir le journal</span></button>'+
      '</section>'+
      '</div>';
  }
  // A personal event has inclusive civil start/end dates. Split visual bars at
  // week boundaries without splitting, duplicating or modifying the event.
  function personalCalendarWeek(year,monthIndex,firstWeekday,week,dayCount){
    const first=1-firstWeekday+7*week;
    const from=Math.max(1,first),to=Math.min(dayCount,first+6);
    if(from>to)return '';
    const prefix=year+'-'+pad(monthIndex+1)+'-';
    const low=prefix+pad(from),high=prefix+pad(to);
    const ranges=state.calendarEvents.filter(e=>e.start<=high&&e.end>=low)
      .map(e=>{
        const starts=e.start>low?e.start:low,ends=e.end<high?e.end:high;
        const startNumber=Number(starts.slice(8)),endNumber=Number(ends.slice(8));
        return {event:e,startColumn:startNumber-first+1,endColumn:endNumber-first+1,
          before:e.start<starts,after:e.end>ends};
      }).sort((a,b)=>a.startColumn-b.startColumn||
        b.endColumn-a.endColumn||a.event.title.localeCompare(b.event.title));
    if(!ranges.length)return '';
    const occupied=[],items=[];
    for(const span of ranges){
      let row=occupied.findIndex(col=>col<span.startColumn);
      if(row===-1){row=occupied.length;occupied.push(0);}
      occupied[row]=span.endColumn;
      const e=span.event,days=span.endColumn-span.startColumn+1;
      const time=e.allDay?'Toute la journée':e.startTime+'–'+e.endTime;
      const announce=e.title+', '+displayDate(e.start)+(e.end!==e.start?' au '+displayDate(e.end):'')+
        ', '+time;
      const title=(e.allDay?'':e.startTime+' · ')+e.title;
      items.push('<button type="button" class="astra-personal-calendar-event event-color-'+e.color+
        (span.before?' continues-before':'')+(span.after?' continues-after':'')+
        (days===1?' is-single-day':'')+
        '" style="grid-column:'+span.startColumn+' / span '+days+';grid-row:'+(row+1)+
        '" data-personal-edit="'+safe(e.id)+'" aria-label="'+safe(announce)+'" title="'+safe(announce)+'">'+
        '<span class="astra-personal-calendar-title" aria-hidden="true">'+safe(title)+'</span></button>');
    }
    return '<div class="astra-personal-calendar-week" role="group" aria-label="Événements personnels de la semaine" '+
      'style="grid-template-rows:repeat('+occupied.length+',minmax(27px,auto))">'+
      items.join('')+'</div>';
  }
  function personalEventEditor(){
    if(personalEditor===null)return '';
    const editing=personalEditor!=='new';
    const saved=editing?state.calendarEvents.find(e=>e.id===personalEditor):null;
    if(editing&&!saved)return '';
    const e={...(saved||{title:'',start:selected,end:selected,allDay:true,
      startTime:'09:00',endTime:'10:00',color:'blue',note:''}),...personalDrafts.get(personalDraftKey())};
    const title=editing?'Modifier l’événement':'Nouvel événement';
    const field=(id,label,type,value,extra='')=>
      '<label class="astra-personal-field" for="'+id+'"><span>'+label+'</span>'+
      '<input id="'+id+'" name="'+id+'" type="'+type+'" value="'+safe(value)+
      '" '+extra+'></label>';
    return '<dialog id="personalEventDialog" class="astra-personal-dialog" aria-labelledby="personalEventDialogTitle">'+
      '<form id="personalEventForm" class="astra-personal-form">'+
      '<div class="astra-personal-dialog-head"><h2 id="personalEventDialogTitle">'+title+'</h2>'+
      '<button type="button" class="astra-personal-close" data-personal-close="1" aria-label="Fermer">×</button></div>'+
      field('personalTitle','Titre','text',e.title,'required maxlength="120" placeholder="Nom de l’événement"')+
      '<div class="astra-personal-date-fields">'+
      field('personalStart','Du','date',e.start,'required min="1900-01-01" max="2100-12-31"')+
      field('personalEnd','Au (inclus)','date',e.end,'required min="1900-01-01" max="2100-12-31"')+
      '</div>'+
      '<label class="astra-personal-all-day"><input type="checkbox" id="personalAllDay"'+(e.allDay?' checked':'')+
      '> Toute la journée</label>'+
      '<div class="astra-personal-time-fields" id="personalTimeFields"'+(e.allDay?' hidden':'')+'>'+
      field('personalStartTime','Heure de début','time',e.startTime||'09:00')+
      field('personalEndTime','Heure de fin','time',e.endTime||'10:00')+'</div>'+
      '<label class="astra-personal-field" for="personalColor"><span>Couleur</span>'+
      '<select id="personalColor">'+calendarColors.map(color=>
      '<option value="'+color+'"'+(e.color===color?' selected':'')+'>'+({
        blue:'Bleu',purple:'Violet',green:'Vert',orange:'Orange',rose:'Rose',slate:'Gris'
      })[color]+'</option>').join('')+'</select></label>'+
      '<label class="astra-personal-field" for="personalNote"><span>Description (facultative)</span>'+
      '<textarea id="personalNote" maxlength="3000" rows="3">'+safe(e.note)+'</textarea></label>'+
      '<p class="astra-personal-error" id="personalEventError" role="alert" hidden></p>'+
      '<div class="astra-personal-actions">'+
      (editing?'<button type="button" class="astra-personal-delete" data-personal-delete="'+safe(e.id)+'">Supprimer</button>':'')+
      '<button type="submit" class="astra-personal-save">'+(editing?'Enregistrer les modifications':'Créer l’événement')+'</button>'+
      '</div><p class="tiny">Enregistré uniquement sur cet appareil · inclus dans la sauvegarde JSON.</p>'+
      '</form></dialog>';
  }
  function calendarDayInspector(){
    if(!calendarSheet)return '';
    const personal=state.calendarEvents.filter(e=>e.start<=selected&&e.end>=selected)
      .sort((a,b)=>a.start.localeCompare(b.start)||a.title.localeCompare(b.title));
    const astro=dayEvents(currentDay());
    const period=calendarInterval&&calendarInterval.year===month.getFullYear()&&
      calendarInterval.month===month.getMonth()?calendarInterval:null;
    const ingress=result?.days?.[selected]?.sunIngress;
    const ingressText=ingress?' · Passage '+safe(ingress.fromSign)+' → '+safe(ingress.toSign)+
      ' à '+safe(new Intl.DateTimeFormat('fr-FR',{hour:'2-digit',minute:'2-digit',
        timeZone:state.profile?.timezone||detectedZone}).format(new Date(ingress.at)))+
      ' · affichage moitié-moitié (visuel)':'';
    const periodText=period?
      '<p class="astra-calendar-sheet-solar">☉ Soleil en '+
      safe(period.index===null?'signe indisponible':zodiacNames[period.index])+
      ' · du '+period.start+' au '+period.end+ingressText+'</p>':
      ingressText?'<p class="astra-calendar-sheet-solar">☉ '+ingressText.slice(3)+'</p>':'';
    const list=personal.map(e=>{
      const dates=e.start===e.end?displayDate(e.start):
        displayDate(e.start)+' au '+displayDate(e.end);
      return '<button type="button" class="astra-calendar-inspector-event event-color-'+e.color+
        '" data-personal-edit="'+safe(e.id)+'"><b>'+safe(e.title)+'</b>'+
        '<span>'+safe(dates)+(e.allDay?' · Toute la journée':' · '+safe(e.startTime+'–'+e.endTime))+
        '</span></button>';
    }).join('')+astro.map(row).join('');
    return '<dialog class="astra-personal-dialog astra-calendar-day-dialog" id="calendarDayDialog" aria-labelledby="calendarDayDialogTitle">'+
      '<div class="astra-personal-dialog-head"><h2 id="calendarDayDialogTitle">'+safe(displayDate(selected))+'</h2>'+
      '<button type="button" class="astra-personal-close" data-calendar-sheet-close="1" aria-label="Fermer">×</button></div>'+
      periodText+'<div class="astra-calendar-inspector-list">'+(list||'<p class="astra-calendar-empty">Aucun événement ce jour.</p>')+'</div>'+
      '<div class="astra-personal-actions"><button type="button" class="astra-personal-save" data-personal-new="1">+ Ajouter un événement</button>'+
      '<button type="button" class="astra-calendar-inspector-sky" data-calendar-open-day="1">Voir le ciel de cette journée</button></div></dialog>';
  }
  function calendar() {
    const year=month.getFullYear(),m=month.getMonth(),weekday=(new Date(year,m,1).getDay()+6)%7,count=new Date(year,m+1,0).getDate();
    const cells=[];
    const periods=state.profile?solarMonthPeriods(year,m,count):null;
    const weekCount=Math.ceil((weekday+count)/7);
    const visiblePeriods=state.profile&&result?solarVisiblePeriods(year,m,weekday,weekCount):null;
    const todayKey=isoDay(new Date());
    for(let d=1;d<=count;d++){
      const day=`${year}-${pad(m+1)}-${pad(d)}`,entry=classify(result?.days?.[day]);
      const total=entry.exact.length+entry.sky.length;
      const personalCount=state.calendarEvents.filter(e=>e.start<=day&&e.end>=day).length;
      const calendarDay=result?.days?.[day];
      // Mark lunar phases independently of Calendar event filters.
      const sky=calendarDay?.sky||[];
      const isNew=sky.some(e=>e.type==='moon'&&e.name==='Nouvelle Lune');
      const isFull=sky.some(e=>e.type==='moon'&&e.name==='Pleine Lune');
      const phase=isNew?'new':isFull?'full':null;
      const phaseLabel=phase==='new'?'Nouvelle Lune':phase==='full'?'Pleine Lune':'';
      const solarIndex=solarSignIndex(calendarDay?.sunLongitudeAtNoon);
      const solarNameForDay=solarIndex===null?'Position solaire indisponible':'Soleil en '+zodiacNames[solarIndex]+' à midi';
      const ingress=calendarDay?.sunIngress;
      const ingressLabel=ingress?', passage '+ingress.fromSign+' → '+ingress.toSign+' (ruban partagé 50/50)':'';
      const phaseAngle=calendarDay?.moonPhaseAtNoon;
      const phaseName=lunarLabel(phaseAngle);
      const moonIndicator=Number.isFinite(phaseAngle)?
        '<span class="moon-phase-badge" aria-hidden="true">'+moonPhaseIcon(phaseAngle)+'</span>':'';
      const countLabel=(n,singular,plural)=>n+' '+(n===1?singular:plural);
      const eventLabels=[
        total?countLabel(total,'événement exact','événements exacts'):'',
        personalCount?countLabel(personalCount,'événement personnel','événements personnels'):'',
        entry.active.length?countLabel(entry.active.length,'aspect actif','aspects actifs'):''
      ].filter(Boolean);
      const eventContext=eventLabels.length?eventLabels.join(', '):'Aucun événement ni aspect actif affiché';
      cells.push(`<button type="button" class="day ${day===selected?'selected':''} ${day===isoDay(new Date())?'today':''} ${phase?'moon-'+phase:''}" data-day="${day}" aria-pressed="${day===selected}" ${day===todayKey?'aria-current="date"':''} aria-label="${safe(displayDate(day))}, ${safe(eventContext)}${Number.isFinite(phaseAngle)?', '+phaseName+' à midi':''}${phase?', '+phaseLabel:''}, ${solarNameForDay}${ingressLabel}" data-solar-element="${solarIndex===null?'unknown':['fire','earth','air','water'][solarIndex%4]}"${ingress?' data-solar-ingress="true"':''}><span class="astra-calendar-date-number">${d}</span><span class="count" aria-hidden="true">${total?total+' ✦':entry.active.length?entry.active.length+' ~':''}</span>${moonIndicator}${state.journal[day]?'<span class="pinhole"></span>':''}</button>`);
    }
    // One continuous solar ribbon behind each week's dates, not seven cards.
    const weeks=[];
    for(let week=0;week<weekCount;week++){
      const first=1-weekday+7*week;
      const personal=personalCalendarWeek(year,m,weekday,week,count);
      if(personal)weeks.push(personal);
      const dates=[];
      for(let c=0;c<7;c++){
        const number=first+c;
        if(number>=1&&number<=count){
          dates.push(cells[number-1]);
        }else{
          // Context dates complete the Monday–Sunday grid, but never extend
          // the current month's solar ribbon or duplicate its calculations.
          const adjacent=isoDay(new Date(year,m,number));
          const outsideSky=visiblePeriods?.days?.[week*7+c]?.sky;
          const outsidePhase=outsideSky?.moonPhaseAtNoon;
          const outsideMajor=visiblePeriods?.majorPhases?.get(adjacent);
          const outsideMoon=Number.isFinite(outsidePhase)?
            '<span class="moon-phase-badge" aria-hidden="true">'+moonPhaseIcon(outsidePhase)+'</span>':'';
          dates.push('<button type="button" class="astra-adjacent-day'+
            (outsideMajor?' moon-'+outsideMajor:'')+'" data-day="'+adjacent+
            '" aria-label="'+safe(displayDate(adjacent))+', hors du mois affiché'+
            (Number.isFinite(outsidePhase)?', '+lunarLabel(outsidePhase)+' à midi':'')+
            (outsideMajor?', '+(outsideMajor==='new'?'Nouvelle Lune':'Pleine Lune'):'')+
            '">'+new Date(year,m,number).getDate()+outsideMoon+'</button>');
        }
      }
      weeks.push('<div class="astra-calendar-date-week">'+
        (visiblePeriods?solarCalendarBackdropWeek(year,m,weekday,week,visiblePeriods):'')+
        dates.join('')+'</div>');
    }
    // Full-size alternative when seven 48px targets do not fit.
    const accessibleDates='<select class="astra-calendar-date-picker" id="astraCalendarDatePicker" aria-label="Date du calendrier">'+
      Array.from({length:count},(_,i)=>{const day=`${year}-${pad(m+1)}-${pad(i+1)}`;
        return '<option value="'+day+'"'+(day===selected?' selected':'')+'>'+safe(displayDate(day))+'</option>';}).join('')+'</select>';
    return header('Calendrier')+
      birthTimeWarning()+
      '<div class="month-head astra-calendar-month-head">'+
      '<button type="button" class="arrow" data-month="-1" aria-label="Mois précédent">‹</button>'+
      '<h2>'+safe(new Intl.DateTimeFormat('fr-FR',{month:'long',year:'numeric'}).format(month))+'</h2>'+
      '<button type="button" class="arrow" data-month="1" aria-label="Mois suivant">›</button></div>'+

      '<div class="calendar astra-calendar-board">'+accessibleDates+'<div class="cal-grid">'+['L','M','M','J','V','S','D'].map((x,i)=>
      '<span class="weekday"><span aria-hidden="true">'+x+'</span><span class="astra-sr-only">'+['Lundi','Mardi','Mercredi','Jeudi','Vendredi','Samedi','Dimanche'][i]+'</span></span>').join('')+weeks.join('')+'</div>'+
      (periods?solarMonthSummary(periods):'')+
      (state.profile?'<div class="calendar-phase-legend" aria-label="Légende des marqueurs du calendrier">'+
      '<span class="cal-legend-item"><span class="moon-phase-legend-dot new" aria-hidden="true">'+moonPhaseIcon(0)+'</span> Nouvelle Lune</span>'+
      '<span class="cal-legend-item"><span class="moon-phase-legend-dot full" aria-hidden="true">'+moonPhaseIcon(180)+'</span> Pleine Lune</span>'+
      '</div>':'')+
      '</div>'+
      status()+monthOverview()+calendarDayInspector()+personalEventEditor()+detailView();
  }
  function initDraft() {
    if(journalDraftDate!==selected||!journalDraft){
      const existing=state.journalDrafts[selected]||state.journal[selected]||{};
      journalDraft={mood:existing.mood??3,energy:existing.energy??3,tags:[...(existing.tags||[])],note:existing.note||''};
      journalDraftDate=selected;
    }
  }
  function captureDraft(){
    initDraft();
    const note=$('journalNote');if(note)journalDraft.note=note.value;
  }
  // Drafts are independent of published entries and keyed by civil date.
  function persistJournalDraft(){
    // Match v1 recovery without giving unpublished drafts a publication time.
    state.journalDrafts[selected]={...journalDraft,tags:[...journalDraft.tags],updatedAt:''};
    persist();
  }
  function summary() {
    const end=new Date(selected+'T12:00:00Z');end.setUTCDate(end.getUTCDate()-29);
    const start=end.toISOString().slice(0,10);
    const items=Object.entries(state.journal).filter(([d])=>d>=start&&d<=selected).map(([,v])=>v);
    if(!items.length)return '<p class="muted">Aucune entrée sur les 30 derniers jours.</p>';
    const average=k=>{const scores=items.map(v=>v[k]).filter(v=>Number.isInteger(v));return scores.length?(scores.reduce((a,b)=>a+b,0)/scores.length).toFixed(1):'–';};
    return `<div class="insights"><div><b>${items.length}</b><span>jours notés</span></div><div><b>${average('mood')}/5</b><span>humeur moyenne</span></div><div><b>${average('energy')}${average('energy')==='–'?'':'/5'}</b><span>énergie moyenne</span></div></div><p class="tiny">Statistiques descriptives des notes saisies, sans déduction causale à partir des transits.</p>`;
  }
  function journalHistory(){
    const history=Object.entries(state.journal).sort((a,b)=>b[0].localeCompare(a[0])).filter(([day,item])=>!searchTerm||`${day} ${item.note} ${(item.tags||[]).map(t=>themes[t]).join(' ')}`.toLocaleLowerCase('fr').includes(searchTerm.toLocaleLowerCase('fr'))).slice(0,30);
    return history.map(([day,item])=>`<div class="history-item"><b>${safe(day)} · humeur ${item.mood}/5</b>${item.energy?` <small>· énergie ${item.energy}/5</small>`:''}<p>${safe(item.note)}</p>${(item.tags||[]).map(t=>`<span class="tag-outline small-tag">${safe(themes[t]||t)}</span>`).join('')}<button data-day="${day}">Consulter</button></div>`).join('')||'<p class="muted">Aucune note correspondante.</p>';
  }
  function updateJournalSearch(value){
    searchTerm=value.trim().slice(0,100);
    const results=$('journalHistoryResults');if(results)results.innerHTML=journalHistory();
  }
  function journal() {
    initDraft();
    const d=journalDraft;
    return '<button type="button" class="astra-journal-back" data-journal-return="1">← Retour à '+(journalOrigin?.tab==='calendar'?'Calendrier':'Ce jour')+'</button>'+header('Mon journal')+'<div class="astra-section-stack" aria-label="Sections du journal">'+
      `<section class="card astra-reading-card astra-journal-editor astra-card--emphasis" aria-labelledby="journalEditorTitle"><h2 class="card-title" id="journalEditorTitle">${safe(displayDate(selected))}</h2><div class="actions"><button class="ghost" data-offset="-1">Jour précédent</button><button class="ghost" data-offset="1">Jour suivant</button></div>`+
      `<div class="field"><label>Comment tu te sens ?</label><div class="mood-row" role="group" aria-label="Évaluer son humeur sur cinq niveaux">${[1,2,3,4,5].map(n=>`<button type="button" data-mood="${n}" aria-pressed="${d.mood===n}" aria-label="Humeur ${n} sur 5" class="mood ${d.mood===n?'on':''}"><span class="mood-symbol" aria-hidden="true">${moodSymbols[n]}</span><span>${['','Très bas','Bas','Moyen','Bien','Très bien'][n]}</span></button>`).join('')}</div></div>`+
      `<div class="field"><label for="energyRange">Ton énergie · <output id="energyValue">${d.energy}/5</output></label><input id="energyRange" type="range" min="1" max="5" value="${d.energy}" step="1"></div>`+
      `<fieldset class="tags-field"><legend>Thèmes de la journée (facultatif)</legend><div class="tag-buttons">${Object.entries(themes).map(([code,label])=>`<button type="button" data-tag="${code}" aria-pressed="${d.tags.includes(code)}" class="tag-button ${d.tags.includes(code)?'on':''}">${label}</button>`).join('')}</div></fieldset>`+
      `<div class="field"><label for="journalNote">Quelques mots sur ta journée</label><textarea id="journalNote" maxlength="10000" spellcheck="true" placeholder="Qu’as-tu vécu ou ressenti aujourd’hui ?">${safe(d.note)}</textarea></div><button class="primary full" data-save="1">Enregistrer ma journée</button>${state.journal[selected]?'<button class="subnav danger" data-delete-note="1">Supprimer cette note</button>':''}</section>`+
      `<section class="card astra-reading-card astra-journal-summary" aria-labelledby="journalSummaryTitle"><h2 class="card-title" id="journalSummaryTitle">Ton mois en chiffres</h2>${summary()}</section>`+
      `<section class="card astra-reading-card astra-journal-history" aria-labelledby="journalHistoryTitle"><h2 class="card-title" id="journalHistoryTitle">Historique</h2><div class="field"><label for="journalSearch">Rechercher dans mes notes</label><input id="journalSearch" type="search" value="${safe(searchTerm)}" placeholder="Mot-clé, date ou thème"></div><div id="journalHistoryResults">${journalHistory()}</div></section></div>`;
  }
  const zodiacSymbols=['♈','♉','♊','♋','♌','♍','♎','♏','♐','♑','♒','♓'];
  const zodiacNames=['Bélier','Taureau','Gémeaux','Cancer','Lion','Vierge',
    'Balance','Scorpion','Sagittaire','Capricorne','Verseau','Poissons'];
  const natalGlyphs={Sun:'☉',Moon:'☾',Mercury:'☿',Venus:'♀',Mars:'♂',Jupiter:'♃',Saturn:'♄',Uranus:'♅',Neptune:'♆',Pluto:'♇'};
  const aspectColors={Conjonction:'#ad789f',Sextile:'#599b98','Carré':'#c16e89',Trigone:'#6496c7',Opposition:'#ad7dc0'};
  const polar=(longitude,r,asc)=>{
    const angle=(180-(longitude-asc))*Math.PI/180;
    return [210+r*Math.cos(angle),210+r*Math.sin(angle)];
  };
  // The display mode changes presentation only; astronomical positions stay identical.
  // The natal zodiac is independent of the transit zodiac selection.
  let natalSelection=null;
  let natalTriggerIndex=0;
  const natalDistributionOpen={elements:null,modalities:null};
  // Rebuilding the SVG must preserve where the reader was looking.
  function renderKeepingWheelPosition(){
    const before=$('natalChart')?.querySelector('.natal-wheel-viewport');
    const left=before?.scrollLeft||0,top=before?.scrollTop||0;
    render();
    const after=$('natalChart')?.querySelector('.natal-wheel-viewport');
    if(after){after.scrollLeft=left;after.scrollTop=top;}
  }
  function natalChoose(kind,id,restoreFocus=false,trigger=null){
    if(activeTab==='profile')captureBirthForm();
    const same=natalSelection?.kind===kind&&String(natalSelection.id)===String(id);
    if(trigger&&!trigger.closest('.natal-context-sheet')){
      const attr=kind==='planet'?'data-natal-body':kind==='house'?'data-natal-house':kind==='transit'?'data-transit-body':kind==='contact'?'data-transit-contact':'data-natal-aspect';
      natalTriggerIndex=Math.max(0,Array.from($('natalChart')?.querySelectorAll('['+attr+'="'+id+'"]')||[]).filter(item=>!item.closest('.natal-context-sheet')).indexOf(trigger));
    }
    natalSelection=same?null:{kind,id};
    renderKeepingWheelPosition();
    // A non-modal contextual sheet becomes the reading destination for keyboard users.
    if(restoreFocus){
      const close=$('natalChart')?.querySelector('[data-close-natal-detail]');
      close?.focus({preventScroll:true});
    }
  }
  // Signs are typographic glyphs, not native emoji badges.
  const wheelZodiacGlyph=index=>zodiacSymbols[index]+'\uFE0E';
  // Original angular anti-collision: astronomical anchors and ring radii stay fixed.
  function wheelPlanetLabel(body,lng,asc,{center=210,radius=150,markerRadius=166,dateOnly=false,transit=false,labelLongitude=lng}={}){
    const polarPoint=(longitude,r)=>{
      const angle=(180-(longitude-asc))*Math.PI/180;
      return [(center+r*Math.cos(angle)).toFixed(2),(center+r*Math.sin(angle)).toFixed(2)];
    };
    const [x,y]=polarPoint(labelLongitude,radius),[tx,ty]=polarPoint(lng,markerRadius);
    const active=natalSelection?.kind===(transit?'transit':'planet')&&natalSelection.id===body;
    const classes='natal-hit '+(transit?'natal-transit-hit':'natal-planet-hit')+
      ' '+(body==='Sun'?'is-sun':body==='Moon'?'is-moon':'is-other')+(active?' is-active':'');
    const attr=transit?'data-transit-body':'data-natal-body';
    const [degree,signName]=E.formatSign(lng).split(' ');
    const accessible=safe(planets[body]+' en '+signName+', '+degree+
      (transit?', en transit':'')+(dateOnly&&body==='Moon'?', position indicative':''));
    const shifted=Math.abs(((labelLongitude-lng+540)%360)-180)>1e-5;
    const [lx,ly]=polarPoint(labelLongitude,radius+(markerRadius>=radius?12:-12));
    const leader=shifted?'<line class="wheel-planet-leader" x1="'+tx+'" y1="'+ty+
      '" x2="'+lx+'" y2="'+ly+'" pointer-events="none"/>':'';
    return leader+'<circle class="wheel-true-anchor" cx="'+tx+'" cy="'+ty+'" r="2.7"/>'+
      '<g class="'+classes+'" '+attr+'="'+body+'" data-true-longitude="'+lng.toFixed(6)+
      '" data-label-longitude="'+labelLongitude.toFixed(6)+'" data-wheel-radius="'+radius+
      '" tabindex="0" focusable="true" role="button" aria-label="Voir '+accessible+'" aria-pressed="'+active+'">'+
      '<circle class="wheel-planet-disc" cx="'+x+'" cy="'+y+'" r="17"/>'+
      '<text x="'+x+'" y="'+y+'" text-anchor="middle" dominant-baseline="central" pointer-events="none" class="natal-planet">'+(natalGlyphs[body]||body)+'</text></g>';
  }
  function wheelLabels(positions,asc,options={}){
    // Restore the pre-comparison spacing policy: the shared solver's
    // original 14-degree minimum, on every natal and transit ring.
    const labels=E.layoutPlanetLabels(positions);
    return Object.entries(positions)
      .filter(([,lng])=>Number.isFinite(lng))
      .map(([body,lng])=>wheelPlanetLabel(body,lng,asc,{...options,labelLongitude:labels[body].labelLongitude})).join('');
  }

  function wheelSvg(chart,quiet=false) {
    const h=chart.houses;
    if(!h||!Array.isArray(h.cusps)||h.cusps.length!==12)return '<p class="notice">Maisons indisponibles pour ce profil.</p>';
    const asc=h.ascendant,complete=!quiet&&state.natalView==='complete',sel=natalSelection;
    const activeHouse=sel?.kind==='house'?Number(sel.id):null;
    const inHouse=body=>E.houseOf(chart.positions[body],h.cusps);
    const involved=new Set(sel?.kind==='house'?Object.keys(chart.positions).filter(b=>inHouse(b)===activeHouse):[]);
    if(sel?.kind==='planet')involved.add(sel.id);

    // The zodiac ring is twelve equal 30° sectors; it must never be confused
    // with the variable-width Placidus house ring.
    const segments=[];
    for(let i=0;i<12;i++){
      const start=i*30,end=start+30;
      const [a,b,c,d]=[polar(start,195,asc),polar(end,195,asc),polar(end,169,asc),polar(start,169,asc)];
      const path='M '+a.join(' ')+' A 195 195 0 0 0 '+b.join(' ')+' L '+c.join(' ')+' A 169 169 0 0 1 '+d.join(' ')+' Z';
      const [gx,gy]=polar(start+15,182,asc);
      segments.push('<path class="wheel-zodiac-sector '+(i%2?'is-odd':'is-even')+' zodiac-element-'+['fire','earth','air','water'][i%4]+
        '" d="'+path+'" fill="'+(i%2?'#eee5f6':'#faf5ff')+'" stroke="#a38cb9" stroke-width="1.2"/>'+
        '<text x="'+gx+'" y="'+gy+'" text-anchor="middle" dominant-baseline="central" class="zodiac-symbol">'+wheelZodiacGlyph(i)+'</text>');
    }

    const houses=h.cusps.map((lng,i)=>{
      const end=h.cusps[(i+1)%12],span=(end-lng+360)%360,large=span>180?1:0;
      const a=polar(lng,121,asc),b=polar(end,121,asc),c=polar(end,95,asc),d=polar(lng,95,asc);
      return '<path class="wheel-house-sector '+(i%2?'is-odd':'is-even')+'" d="M '+a.join(' ')+' A 121 121 0 '+large+' 0 '+b.join(' ')+
        ' L '+c.join(' ')+' A 95 95 0 '+large+' 1 '+d.join(' ')+' Z" fill="'+(i%2?'#f1ecf7':'#faf7fc')+'"/>';
    });
    let highlight='';
    if(activeHouse!==null&&activeHouse>=1&&activeHouse<=12){
      const start=h.cusps[activeHouse-1],end=h.cusps[activeHouse%12],span=(end-start+360)%360,large=span>180?1:0;
      const a=polar(start,166,asc),b=polar(end,166,asc),c=polar(end,94,asc),d=polar(start,94,asc);
      highlight='<path class="wheel-active-house" d="M '+a.join(' ')+' A 166 166 0 '+large+' 0 '+b.join(' ')+
        ' L '+c.join(' ')+' A 94 94 0 '+large+' 1 '+d.join(' ')+' Z" fill="#e3d1f6" fill-opacity=".62"/>';
    }
    const houseLines=h.cusps.map((v,i)=>{
      const p=polar(v,166,asc),q=polar(v,94,asc),next=h.cusps[(i+1)%12];
      const mid=v+((next-v+360)%360)/2,[tx,ty]=polar(mid,108,asc);
      const major=[0,3,6,9].includes(i),active=activeHouse===i+1;
      return '<line class="wheel-house-divider '+(active?'is-active':major?'is-major':'is-minor')+'" x1="'+p[0]+'" y1="'+p[1]+'" x2="'+q[0]+'" y2="'+q[1]+'" stroke="'+(active?'#50306d':major?'#6c5682':'#9985ac')+'" stroke-width="'+(active?3:major?2.3:1.2)+'"/>'+
        '<g class="natal-hit natal-house-hit'+(active?' is-active':'')+'" data-natal-house="'+(i+1)+'" role="button" tabindex="0" focusable="true" aria-label="Voir maison '+(i+1)+'" aria-pressed="'+active+'">'+
        '<circle cx="'+tx+'" cy="'+ty+'" r="16" fill="transparent"/><text x="'+tx+'" y="'+ty+'" pointer-events="none" text-anchor="middle" dominant-baseline="central" class="house-number">'+(i+1)+'</text></g>';
    });
    const natalAspects=E.filterNatalAspects(chart.aspects||[],state.natalAspectFilter);
    // A few quiet, tight-orb links make the home chart informative at first glance.
    // Full links remain accessible through the Aspects view or chart selection.
    const previewAspects=quiet&&!sel?[...natalAspects]
      .sort((a,b)=>(Math.abs(a.orb??99)-Math.abs(b.orb??99))).slice(0,6):natalAspects;
    const connections=previewAspects.filter(a=>sel?.kind==='aspect' ? sel.id===a.a+'-'+a.b : sel ? involved.has(a.a)||involved.has(a.b) : complete||quiet);
    const aspectLines=connections.map(a=>{
      const p=polar(chart.positions[a.a],77,asc),q=polar(chart.positions[a.b],77,asc);
      return '<line class="wheel-aspect-line'+(sel?' is-emphasized':'')+'" data-aspect-kind="'+safe(a.aspect)+'" x1="'+p[0]+'" y1="'+p[1]+'" x2="'+q[0]+'" y2="'+q[1]+'" stroke="'+(aspectColors[a.aspect]||'#84639d')+'" stroke-width="'+(sel?2.3:1.3)+'" stroke-opacity="'+(sel?'1':quiet?'.70':'.82')+'"/>';
    });

    const glyphs=wheelLabels(chart.positions,asc);
    const ascPoint=polar(asc,194,asc),mcPoint=polar(h.midheaven,194,asc);
    const mcX=Math.max(32,Math.min(388,mcPoint[0]));
    const mcY=Math.max(20,Math.min(397,mcPoint[1]-8));
    return '<svg class="natal-wheel wheel-modern" viewBox="0 0 420 420" role="group" aria-label="Roue du thème natal '+(state.natalZodiac==='tropical'?'tropical':'sidéral')+'. Anneau extérieur : signes égaux, anneau intérieur : maisons. Choisir une planète ou une maison." xmlns="http://www.w3.org/2000/svg">'+
      '<title>Thème natal interactif : signes, maisons, planètes et aspects</title>'+
      '<circle class="wheel-paper" cx="210" cy="210" r="198" fill="#fff" stroke="#7d639a" stroke-width="1.3"/>'+
      segments.join('')+
      '<circle class="wheel-zodiac-inner" cx="210" cy="210" r="169" fill="#fff" stroke="#9d88b4" stroke-width="1.5"/>'+
      '<circle class="wheel-house-backdrop" cx="210" cy="210" r="121" fill="#fbf9fd" stroke="#9b85b2" stroke-width="1.5"/>'+
      houses.join('')+highlight+houseLines.join('')+
      '<circle class="wheel-aspect-backdrop" cx="210" cy="210" r="94" fill="#fff" stroke="#9b85b2" stroke-width="1.4"/>'+
      aspectLines.join('')+
      glyphs+'<text x="'+(ascPoint[0]+7)+'" y="'+(ascPoint[1]-7)+'" class="angle-label" text-anchor="start">ASC</text>'+
      '<text x="'+mcX+'" y="'+mcY+'" class="angle-label" text-anchor="middle">MC</text></svg>';
  }
  // A date-only chart is intentionally NOT a 12-house horoscope.
  // A fixed 0° orientation replaces the unknown Ascendant.
  function wheelSvgDateOnly(chart,quiet=false){
    const asc=0;
    const segments=[];
    for(let i=0;i<12;i++){
      const start=i*30,end=start+30;
      const [a,b,c,d]=[polar(start,195,asc),polar(end,195,asc),polar(end,166,asc),polar(start,166,asc)];
      const [x,y]=polar(start+15,181,asc);
      segments.push('<path class="wheel-zodiac-sector '+(i%2?'is-odd':'is-even')+' zodiac-element-'+['fire','earth','air','water'][i%4]+
        '" d="M '+a.join(' ')+' A 195 195 0 0 0 '+b.join(' ')+
        ' L '+c.join(' ')+' A 166 166 0 0 1 '+d.join(' ')+' Z" fill="'+(i%2?'#eee5f6':'#faf5ff')+'" stroke="#a38cb9"/>'+
        '<text x="'+x+'" y="'+y+'" text-anchor="middle" dominant-baseline="central" class="zodiac-symbol">'+wheelZodiacGlyph(i)+'</text>');
    }
    const sel=natalSelection,complete=!quiet&&state.natalView==='complete';
    const dateAspects=E.filterNatalAspects(chart.aspects||[],state.natalAspectFilter);
    const visibleAspects=quiet&&!sel?[...dateAspects]
      .sort((a,b)=>Math.abs(a.orb??99)-Math.abs(b.orb??99)).slice(0,6):dateAspects;
    const connections=visibleAspects
      .filter(a=>sel?.kind==='aspect'?sel.id===a.a+'-'+a.b:sel?.kind==='planet'?(sel.id===a.a||sel.id===a.b):complete||quiet);
    const lines=connections.map(a=>{
      const p=polar(chart.positions[a.a],85,asc),q=polar(chart.positions[a.b],85,asc);
      return '<line class="wheel-aspect-line" x1="'+p[0]+'" y1="'+p[1]+'" x2="'+q[0]+'" y2="'+q[1]+'" stroke="'+(aspectColors[a.aspect]||'#84639d')+'" stroke-width="1.5" stroke-opacity="'+(quiet&&!sel?'.62':'.85')+'"/>';
    });
    const bodies=wheelLabels(chart.positions,asc,{radius:149,markerRadius:164,dateOnly:true});
    return '<svg class="natal-wheel wheel-modern wheel-date-only" viewBox="0 0 420 420" role="group" aria-label="Roue du zodiaque sans maisons ni Ascendant, heure natale inconnue" xmlns="http://www.w3.org/2000/svg">'+
      '<title>Positions zodiacales indicatives pour midi local ; heure inconnue</title>'+
      '<circle class="wheel-paper" cx="210" cy="210" r="198" fill="#fff"/>'+segments.join('')+
      '<circle class="wheel-zodiac-inner" cx="210" cy="210" r="165" fill="#fff" stroke="#a38cb9"/>'+
      '<circle class="wheel-aspect-backdrop" cx="210" cy="210" r="98" fill="#fff" stroke="#a38cb9"/>'+
      lines.join('')+
      bodies+'</svg>';
  }

  function renderNatalDistribution(chart){
    const data=E.natalDistribution(chart.positions);
    if(!data.total)return '';
    const elements=[['fire','Feu'],['earth','Terre'],['air','Air'],['water','Eau']];
    const modalities=[['cardinal','Cardinal'],['fixed','Fixe'],['mutable','Mutable']];
    const selected=natalDistributionOpen.elements;
    const percent=count=>new Intl.NumberFormat('fr-FR',{style:'percent',maximumFractionDigits:1}).format(count/data.total);
    const chevron='<svg class="natal-distribution-chevron" viewBox="0 0 16 16" aria-hidden="true" focusable="false"><path d="M6 3.5 10.5 8 6 12.5"/></svg>';
    const button=(group,key,label,value,extra='')=>{
      const expanded=natalDistributionOpen[group]===key;
      return '<button type="button" class="natal-distribution-toggle" data-distribution-group="'+group+'" data-distribution-key="'+key+'" aria-expanded="'+expanded+'" aria-controls="natal-distribution-'+group+'">'+
        extra+'<span>'+label+'</span><strong>'+value+'</strong>'+chevron+'</button>';
    };
    const members=(group,labels)=>{
      const key=natalDistributionOpen[group],entry=labels.find(([id])=>id===key);
      const rows=entry?data.members[group][key]:[];
      return '<div class="natal-distribution-members" id="natal-distribution-'+group+'"'+(entry?'':' hidden')+'>'+
        (entry?'<div class="natal-distribution-members-head"><strong>'+entry[1]+'</strong><span>'+rows.length+' / '+data.total+' astres</span></div>'+
          (rows.length?rows.map(({body,sign})=>'<button type="button" class="natal-distribution-member" data-natal-body="'+body+'"><span class="natal-distribution-glyph" aria-hidden="true">'+natalGlyphs[body]+'\uFE0E</span><span>'+safe(planets[body])+'</span><span>'+safe(sign)+'</span></button>').join(''):
            '<p class="natal-distribution-empty">Aucun astre</p>'):'')+'</div>';
    };
    let offset=0;
    const segments=elements.map(([key])=>{
      const length=100*data.elements[key]/data.total;
      const start=offset;offset+=length;
      return length?'<circle class="natal-distribution-segment'+(selected?(selected===key?' is-selected':' is-muted'):'')+'" data-element="'+key+'" cx="60" cy="60" r="46" pathLength="100" stroke-dasharray="'+length+' '+(100-length)+'" stroke-dashoffset="'+(-start)+'" transform="rotate(-90 60 60)"/>':'';
    }).join('');
    return '<section class="natal-distribution" aria-label="Répartition du thème natal">'+
      '<div class="natal-distribution-grid">'+
      '<figure class="natal-distribution-figure"><h3>Éléments</h3><div class="natal-element-layout">'+
      '<svg class="natal-element-donut" viewBox="0 0 120 120" aria-hidden="true" focusable="false">'+
      '<circle class="natal-distribution-track" cx="60" cy="60" r="46"/>'+segments+
      '<text class="natal-distribution-total" x="60" y="58" text-anchor="middle">'+(selected?percent(data.elements[selected]):data.total)+'</text>'+
      '<text class="natal-distribution-unit" x="60" y="75" text-anchor="middle">'+(selected?elements.find(([key])=>key===selected)[1]:'astres')+'</text></svg>'+
      '<ul class="natal-element-legend">'+elements.map(([key,label])=>
        '<li data-element="'+key+'">'+button('elements',key,label,percent(data.elements[key]),'<span class="natal-element-dot" aria-hidden="true"></span>')+'</li>').join('')+
      '</ul></div>'+members('elements',elements)+'</figure>'+
      '<figure class="natal-distribution-figure"><h3>Modalités</h3><ul class="natal-modality-list">'+
      modalities.map(([key,label])=>'<li>'+button('modalities',key,label,data.modalities[key])+
        '<svg viewBox="0 0 100 8" preserveAspectRatio="none" aria-hidden="true" focusable="false">'+
        '<rect class="natal-modality-track" width="100" height="8" rx="2"/>'+
        '<rect class="natal-modality-fill" width="'+(100*data.modalities[key]/data.total)+'" height="8" rx="2"/></svg></li>').join('')+
      '</ul>'+members('modalities',modalities)+'</figure></div>'+
      '<p class="natal-distribution-caption">'+data.total+' astres · Sans pondération'+(chart.approximateNoon?' · Positions indicatives à midi':'')+'</p></section>';
  }

  function renderNatalDignities(body,longitude,approximate){
    const dignity=E.natalDignities(body,longitude);
    const labels=dignity.traditional?(dignity.statuses.length?dignity.statuses:['Aucun des quatre statuts']):['Non défini dans le système classique'];
    return '<div class="natal-dignity"><span class="natal-dignity-label">Dignités classiques'+(approximate?' (indicatives)':'')+'</span>'+
      '<ul>'+labels.map(label=>'<li>'+safe(label)+'</li>').join('')+'</ul></div>';
  }

  function natalDetail(chart){
    const sel=natalSelection,h=chart.houses;
    const fmt=lng=>safe(chart.approximateNoon?'≈ '+E.formatSign(lng):E.formatSignExact(lng));
    if(!sel)return '<div class="natal-selected-empty">Sélectionne une planète, une maison ou un aspect pour afficher ses données et leur lecture astrologique.</div>';
    let text=null,technical='',aspectHelp='',dignities='';
    if(sel.kind==='planet'){
      const lng=chart.positions[sel.id];
      if(!Number.isFinite(lng))return '';
      const house=h?E.houseOf(lng,h.cusps):null;
      text=E.describeNatalPlanet(sel.id,lng,house,chart.approximateNoon);
      dignities=renderNatalDignities(sel.id,lng,chart.approximateNoon);
      const related=E.filterNatalAspects(chart.aspects||[],state.natalAspectFilter).filter(a=>a.a===sel.id||a.b===sel.id);
      technical='<p class="natal-value">Position '+fmt(lng)+(house?' · Maison '+house:' · Maisons indisponibles')+'</p>'+
        '<p>Aspects du filtre : '+related.length+'</p>'+
        (related.length?'<div class="natal-related">'+related.map(a=>{
          const other=a.a===sel.id?a.b:a.a;
          return '<button type="button" data-natal-aspect="'+a.a+'-'+a.b+'">'+safe(planets[other])+
            ' · '+safe(a.aspect)+' · '+safe(E.formatOrbExact(a.orb))+'</button>';
        }).join('')+'</div>':'');
      if(chart.approximateNoon&&sel.id==='Moon')technical+='<p class="natal-warning">La Lune peut changer de signe au cours de cette journée : sa position est indicative et ses aspects sont volontairement exclus.</p>';
    }else if(sel.kind==='house'&&h){
      const number=Number(sel.id);
      if(!Number.isInteger(number)||number<1||number>12)return '';
      const lng=h.cusps[number-1],occupants=Object.entries(chart.positions).filter(([,position])=>E.houseOf(position,h.cusps)===number);
      text=E.describeNatalHouse(number,lng,occupants);
      technical='<p class="natal-value">Cuspide '+fmt(lng)+'</p><p>Planètes dans la maison : '+occupants.length+'</p>'+
        '<div class="natal-related">'+occupants.map(([body])=>'<button type="button" data-natal-body="'+body+'">'+safe(planets[body])+'</button>').join('')+'</div>';
    }else if(sel.kind==='aspect'){
      const aspect=(chart.aspects||[]).find(a=>a.a+'-'+a.b===sel.id);
      if(!aspect)return '';
      text=E.describeNatalAspect(aspect);
      aspectHelp=angleReading(aspect.a,aspect.b,aspect.aspect,{delta:aspect.orb});
      technical='<p class="natal-value">'+safe(planets[aspect.a])+' '+safe(aspect.glyph)+' '+safe(planets[aspect.b])+
        ' · Orbe '+safe(E.formatOrbExact(aspect.orb))+'</p>';
    }
    if(!text)return '';
    // Overview is visual-first: a brief symbolic reading, with measurements
    // and reflection accessible on demand. Explorer retains its full reading.
    if(profileScreen==='overview'){
      const pillarBody=sel.kind==='planet'&&['Sun','Moon'].includes(sel.id)?sel.id:
        sel.kind==='house'&&Number(sel.id)===1?'Ascendant':null;
      const longitude=pillarBody==='Ascendant'?h?.ascendant:chart.positions[pillarBody];
      const pillar=pillarBody&&Number.isFinite(longitude)&&E.describeNatalPillar?
        E.describeNatalPillar(pillarBody,longitude):null;
      const symbolic='<div class="natal-symbolic"><b>Lecture astrologique traditionnelle</b><p>'+safe(text.convention)+'</p>'+aspectHelp+'</div>';
      return '<article class="natal-detail-body">'+
        '<h3>'+safe(pillar?.title||text.title)+'</h3>'+dignities+
        (pillar?'<p class="natal-pillar-role">'+safe(pillar.role)+'</p>'+
          '<ul class="natal-pillar-keywords" aria-label="Mots-clés symboliques">'+pillar.keywords.map(word=>'<li>'+safe(word)+'</li>').join('')+'</ul>':symbolic)+
        '<details class="astra-disclosure natal-reading-more"><summary>Approfondir</summary><div class="astra-disclosure-body">'+
        (pillarBody==='Ascendant'?'<p>La lecture de la maison I complète celle de l’Ascendant.</p>':'')+
        technical+'<div class="natal-fact"><b>Donnée calculée</b><p>'+safe(text.astronomy)+'</p></div>'+
        (pillar?symbolic:'')+
        '<div class="natal-reflection"><b>Pour réfléchir</b><p>'+safe(text.question)+'</p></div>'+
        '</div></details></article>';
    }
    return '<article class="natal-detail-body">'+
      '<h3>'+safe(text.title)+'</h3>'+dignities+technical+
      '<div class="natal-fact"><b>Donnée calculée</b><p>'+safe(text.astronomy)+'</p></div>'+
      '<div class="natal-symbolic"><b>Lecture astrologique traditionnelle</b><p>'+safe(text.convention)+'</p>'+aspectHelp+'</div>'+
      '<div class="natal-reflection"><b>Pour réfléchir</b><p>'+safe(text.question)+'</p></div>'+
      '</article>';
  }

  function renderAspectMatrix(chart,filtered){
    const bodies=Object.keys(chart.positions);
    const cells=Object.fromEntries(filtered.map(a=>[a.a+'-'+a.b,a]));
    const head='<tr><th scope="col" class="matrix-corner" aria-label="Planètes">☉</th>'+
      bodies.map(b=>'<th scope="col" title="'+safe(planets[b])+'" aria-label="'+safe(planets[b])+'">'+natalGlyphs[b]+'</th>').join('')+'</tr>';
    const rows=bodies.map((row,i)=>{
      const cols=bodies.map((column,j)=>{
        if(i===j)return '<td class="matrix-diagonal" aria-label="Même planète">·</td>';
        if(j<=i)return '<td class="matrix-empty" aria-label="Sans objet">—</td>';
        const aspect=cells[row+'-'+column]||cells[column+'-'+row];
        if(!aspect)return '<td class="matrix-empty" aria-label="Aucun aspect retenu">—</td>';
        return '<td><button type="button" data-natal-aspect="'+aspect.a+'-'+aspect.b+'" aria-pressed="'+(natalSelection?.kind==='aspect'&&natalSelection.id===aspect.a+'-'+aspect.b)+'" aria-label="'+safe(planets[row])+' et '+safe(planets[column])+', '+safe(aspect.aspect)+', orbe '+safe(E.formatOrbExact(aspect.orb))+'" title="'+safe(aspect.aspect)+' · '+safe(E.formatOrbExact(aspect.orb))+'">'+
          safe(aspect.glyph)+'</button></td>';
      }).join('');
      return '<tr><th scope="row" title="'+safe(planets[row])+'" aria-label="'+safe(planets[row])+'">'+natalGlyphs[row]+'</th>'+cols+'</tr>';
    }).join('');
    return '<section class="natal-matrix-section"><h3 class="natal-subtitle">Matrice des aspects</h3>'+
      '<div class="natal-matrix-scroll" role="region" tabindex="0" aria-label="Matrice des aspects natals, défilement horizontal">'+
      '<table class="natal-matrix"><thead>'+head+'</thead><tbody>'+rows+'</tbody></table></div></section>';
  }
  function doubleWheelSvg(snapshot){
    const chart=snapshot.chart,h=chart.houses,asc=h?h.ascendant:0;
    const sel=natalSelection,full=state.natalView==='complete';
    const p=(lng,r)=>{const a=(180-(lng-asc))*Math.PI/180;return [270+r*Math.cos(a),270+r*Math.sin(a)];};
    const parts=[];
    // Rappel zodiacal commun aux deux anneaux : les longitudes sont comparables.
    for(let i=0;i<12;i++){
      const a=p(i*30,221),b=p((i+1)*30,221),c=p((i+1)*30,196),d=p(i*30,196);
      const t=p(i*30+15,208);
      parts.push('<path class="wheel-zodiac-sector '+(i%2?'is-odd':'is-even')+' zodiac-element-'+['fire','earth','air','water'][i%4]+
        '" d="M '+a.join(' ')+' A 221 221 0 0 0 '+b.join(' ')+
        ' L '+c.join(' ')+' A 196 196 0 0 1 '+d.join(' ')+' Z" fill="'+(i%2?'#eae1f0':'#f8f4fa')+'" stroke="#9d8aaa" stroke-width="1"/>'+
        '<text x="'+t[0]+'" y="'+t[1]+'" text-anchor="middle" dominant-baseline="central" class="zodiac-symbol">'+wheelZodiacGlyph(i)+'</text>');
    }
    const houses=h?h.cusps.map((v,i)=>{
      const a=p(v,132),b=p(v,98),mid=v+((h.cusps[(i+1)%12]-v+360)%360)/2,t=p(mid,113);
      return '<line class="wheel-house-divider" x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+'" stroke="#a58eb4" stroke-width="1.2"/>'+
        '<g class="natal-hit" data-natal-house="'+(i+1)+'" tabindex="0" role="button" focusable="true" aria-label="Voir maison '+(i+1)+'"><circle cx="'+t[0]+'" cy="'+t[1]+'" r="13" fill="transparent"/><text x="'+t[0]+'" y="'+t[1]+'" text-anchor="middle" pointer-events="none" dominant-baseline="central" class="house-number">'+(i+1)+'</text></g>';
    }).join(''):'';
    const active=snapshot.contacts.filter(c=>sel?.kind==='transit'?c.body===sel.id:
      sel?.kind==='planet'?c.natal===sel.id:full).slice(0,full||sel?40:0);
    const links=active.map(c=>{
      const a=p(snapshot.positions[c.body],232),b=p(chart.positions[c.natal],172);
      return '<line class="wheel-transit-contact" x1="'+a[0]+'" y1="'+a[1]+'" x2="'+b[0]+'" y2="'+b[1]+
        '" stroke="#7386a9" stroke-width="'+(sel?2:1.1)+'" stroke-opacity="'+(sel?'.72':'.34')+'"/>';
    }).join('');
    const glyphRing=(positions,transit)=>wheelLabels(positions,asc,{
      center:270,radius:transit?247:172,
      markerRadius:transit?234:189,transit
    });
    return '<svg class="natal-wheel natal-double-wheel wheel-modern" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 540 540" role="group" aria-label="Roue double : planètes natales en violet à l’intérieur, transits en bleu à l’extérieur">'+
      '<title>ASTRA — Roue double natal/transits</title>'+
      '<circle class="wheel-paper" cx="270" cy="270" r="264" fill="#fff" stroke="#bca8c9"/>'+
      '<circle class="wheel-transit-band" cx="270" cy="270" r="232" fill="#f1f8fc" stroke="#a1becd" stroke-width="1.6"/>'+
      parts.join('')+
      '<circle class="wheel-zodiac-inner" cx="270" cy="270" r="193" fill="#fff" stroke="#a48db5"/>'+
      '<circle class="wheel-house-backdrop" cx="270" cy="270" r="133" fill="#faf7fc" stroke="#bba7c9"/>'+
      '<circle class="wheel-aspect-backdrop" cx="270" cy="270" r="98" fill="#fff" stroke="#baa8c8"/>'+
      links+houses+
      glyphRing(chart.positions,false)+
      glyphRing(snapshot.positions,true)+
      '</svg>';
  }
  const transitWindowCache=new Map();
  function transitDetail(snapshot){
    const selected=natalSelection;
    if(selected?.kind==='contact'){
      const contact=snapshot.contacts.find(c=>[c.body,c.natal,c.angle].join('-')===selected.id);
      if(!contact)return '';
      const trendLabels={applying:'Appliquant : les planètes se rapprochent de l’angle exact',
        separating:'Séparant : les planètes s’en éloignent',
        exact:'Angle presque exact à cet instant',
        stable:'Variation trop faible pour déterminer le sens'};
      const key=snapshot.at+'|'+snapshot.mode+'|'+selected.id;
      let windowData=transitWindowCache.get(key);
      if(windowData===undefined){
        try{windowData=E.transitContactWindow?.(state.profile,snapshot.at,contact.body,contact.natal,contact.angle,snapshot.mode)||null;}
        catch{windowData=null;}
        transitWindowCache.set(key,windowData);
        if(transitWindowCache.size>30)transitWindowCache.delete(transitWindowCache.keys().next().value);
      }
      const range=windowData?
        '<p class="natal-value">'+(windowData.start?formatMoment(windowData.start):'Début hors de la période étudiée')+
        ' → '+(windowData.end?formatMoment(windowData.end):'Fin hors de la période étudiée')+'</p>':
        '<p>Fenêtre non disponible pour ce contact.</p>';
      return '<article class="natal-detail-body"><h3>'+safe(planets[contact.body])+' '+safe(contact.glyph)+' '+safe(planets[contact.natal])+'</h3>'+
        '<p class="natal-value">'+safe(contact.aspect)+' · Angle '+contact.angle+'° · Écart '+safe(E.formatOrbExact(contact.delta))+
        ' (orbe '+safe(E.formatOrbExact(contact.orb))+')</p>'+
        '<div class="natal-fact"><b>Évolution du contact</b><p>'+safe(trendLabels[contact.trend]||'Sens non disponible')+'</p></div>'+
        '<div class="natal-fact"><b>Période dans l’orbe automatique (estimation)</b>'+range+
        '<p>Durée approchée entre l’entrée et la sortie de l’orbe retenu, hors éventuels retours rétrogrades.</p></div>'+
        '<div class="natal-symbolic"><b>Comprendre cet aspect</b>'+angleReading(contact.body,contact.natal,contact.aspect,{transit:true,delta:contact.delta,allowedOrb:contact.orb,summary:true})+'</div>'+
        '</article>';
    }
    if(selected?.kind!=='transit')return natalDetail(snapshot.chart);
    const lng=snapshot.positions[selected.id];
    if(!Number.isFinite(lng))return '';
    const contacts=snapshot.contacts.filter(c=>c.body===selected.id);
    return '<article class="natal-detail-body"><h3>'+safe(planets[selected.id])+' — transit</h3>'+
      '<div class="natal-fact"><b>Position à l’instant choisi</b><p>'+safe(E.formatSignExact(lng))+
      ' · '+safe(snapshot.at.replace('T',' ').replace('.000Z',' UTC'))+'</p></div>'+
      '<div class="natal-symbolic"><b>Aspects actifs aux positions natales</b>'+
      (contacts.length?'<div class="natal-related">'+contacts.map(c=>
        '<p>'+safe(planets[c.body])+' '+safe(c.glyph)+' '+safe(planets[c.natal])+
        ' · '+safe(E.formatOrbExact(c.delta))+' d’écart (orbe '+safe(E.formatOrbExact(c.orb))+')</p>').join('')+'</div>':'<p>Aucun contact dans les orbes automatiques.</p>')+
      '</div></article>';
  }

  function renderNatalChart(chart){
    const isOverview=profileScreen==='overview',isSettings=profileScreen==='settings',isCompare=profileScreen==='compare';
    const h=chart.houses,isFull=state.natalView==='complete'||profileScreen==='explore',isTropical=state.natalZodiac==='tropical';
    const uncertain=chart.approximateNoon===true;
    const house=lng=>h?E.houseOf(lng,h.cusps):null;
    const controls='<div class="natal-control-stack">'+
      '<div class="natal-control"><span>Affichage</span><div role="group" aria-label="Niveau de détail du thème natal" class="natal-segments">'+
      '<button type="button" data-natal-view="essential" aria-pressed="'+(!isFull)+'" class="'+(!isFull?'on':'')+'">Essentiel</button>'+
      '<button type="button" data-natal-view="complete" aria-pressed="'+isFull+'" class="'+(isFull?'on':'')+'">Complet</button></div></div>'+
      '</div>';
    const filterNames={all:'Tous',Conjonction:'Conjonctions',Sextile:'Sextiles',Carré:'Carrés',Trigone:'Trigones',Opposition:'Oppositions'};
    const filterBar='<section class="natal-filter"><h3 class="natal-subtitle">Filtrer les aspects natals</h3>'+
      '<div class="natal-filter-items" role="group" aria-label="Type d’aspect natal">'+
      Object.entries(filterNames).map(([name,label])=>{
        const count=name==='all'?(chart.aspects||[]).length:(chart.aspects||[]).filter(a=>a.aspect===name).length;
        return '<button type="button" data-natal-aspect-filter="'+name+'" aria-pressed="'+(state.natalAspectFilter===name)+'" class="'+(state.natalAspectFilter===name?'selected':'')+'">'+label+' <span>'+count+'</span></button>';
      }).join('')+'</div></section>';

    const advancedControls='<section class="natal-advanced" aria-label="Outils du thème natal">'+
      '<div class="natal-advanced-top"><div class="natal-control"><span>Roue astrologique</span><div class="natal-advanced-buttons" role="group" aria-label="Disposition de la roue">'+
      '<button type="button" data-wheel-layout="natal" aria-pressed="'+(state.wheelLayout==='natal')+'" class="'+(state.wheelLayout==='natal'?'selected':'')+'">Natal</button>'+
      '<button type="button" data-wheel-layout="double" aria-pressed="'+(state.wheelLayout==='double')+'" class="'+(state.wheelLayout==='double'?'selected':'')+'">Natal + transits</button></div></div></div>'+
      (state.wheelLayout==='double'?'<div class="natal-transit-time"><label for="transitDay">Date du transit<input id="transitDay" type="date" min="1900-01-01" max="2100-12-31" value="'+safe(state.transitDay)+'"></label>'+
        '<label for="transitTime">Heure locale du transit<input id="transitTime" type="time" value="'+safe(state.transitTime)+'"></label></div>'+
        '<p class="tiny">Fuseau de l’appareil : '+safe(detectedZone)+'. Les positions sont recalculées à l’instant choisi.</p>':'')+
      '<div class="natal-toolstrip"><div role="group" aria-label="Zoom de la roue" class="natal-zoom">'+
      '<button type="button" data-natal-zoom="-0.25" aria-label="Dézoomer" '+(state.natalZoom<=1?'disabled':'')+'>−</button>'+
      '<button type="button" data-natal-zoom="reset" aria-label="Réinitialiser le zoom">'+Math.round(state.natalZoom*100)+' %</button>'+
      '<button type="button" data-natal-zoom="0.25" aria-label="Zoomer" '+(state.natalZoom>=2?'disabled':'')+'>+</button></div></div></section>';
    let transitSnapshot=null,transitError='';
    if(isCompare||(isSettings&&state.wheelLayout==='double')){
      try{
        const instant=E.localToUtc(state.transitDay,state.transitTime,detectedZone);
        transitSnapshot=E.transitSnapshot(state.profile,instant,state.natalZodiac,state.houseSystem);
      }catch(err){transitError=err?.message||'Date de transit invalide';}
    }
    const svg=isOverview?(h?wheelSvg(chart,state.natalView!=='complete'):wheelSvgDateOnly(chart,state.natalView!=='complete')):
      (isCompare||isSettings)&&transitSnapshot?doubleWheelSvg(transitSnapshot):h?wheelSvg(chart):wheelSvgDateOnly(chart);
    // The default wheel fits phone width; explicit zoom creates internal scroll.
    const resized=svg.replace(/class="natal-wheel([^"]*)"/,
      (_,rest)=>'class="natal-wheel'+rest+'" style="width:calc(100% * '+state.natalZoom+');min-width:0;max-width:none"');
    const selectedDetail=transitSnapshot&&['transit','contact'].includes(natalSelection?.kind)?transitDetail(transitSnapshot):natalDetail(chart);
    const filtered=E.filterNatalAspects(chart.aspects||[],state.natalAspectFilter);
    const roman=['','I','II','III','IV','V','VI','VII','VIII','IX','X','XI','XII'];
    const showDegrees=state.showNatalDegrees;
    const bodyButtons=Object.entries(chart.positions).map(([body,lng])=>{
      const signIndex=Math.floor(((lng%360)+360)%360/30);
      const minutes=Math.min(1799,Math.floor((((lng%30)+30)%30)*60+1e-7));
      const degree=pad(Math.floor(minutes/60))+'°'+pad(minutes%60);
      const retro=chart.retrogrades?.[body]===true;
      const approx=uncertain&&body==='Moon';
      const signName=zodiacNames[signIndex];
      const houseNumber=house(lng);
      return '<button type="button" class="natal-position" data-natal-body="'+body+'" aria-pressed="'+(natalSelection?.kind==='planet'&&natalSelection.id===body)+'" aria-label="'+safe(planets[body]+' en '+signName+(retro?', rétrograde':'')+(showDegrees?', '+degree:'')+(houseNumber?', maison '+houseNumber:'')+(approx?', position indicative':''))+'">'+
        '<span class="position-planet"><span class="position-glyph" aria-hidden="true">'+natalGlyphs[body]+'\uFE0E</span><span>'+safe(planets[body])+'</span></span>'+
        '<span class="position-retrograde" aria-hidden="true">'+(retro?'R':'')+'</span>'+
        '<span class="position-value"><span class="position-sign-glyph" data-element="'+['fire','earth','air','water'][signIndex%4]+'" aria-hidden="true">'+zodiacSymbols[signIndex]+'\uFE0E</span><span>'+safe(signName)+(approx?' ≈':'')+'</span></span>'+
        (showDegrees?'<span class="position-degree">'+(uncertain?'≈ ':'')+degree+'</span>':'')+
        (h?'<span class="position-house">'+(roman[houseNumber]||'—')+'</span>':'')+'</button>';
    }).join('');
    const planetTable='<div class="natal-positions astra-table-scroll natal-position-table'+(showDegrees?' has-degrees':'')+(h?' has-houses':'')+'" role="region" aria-label="Positions planétaires" tabindex="0">'+
      '<div class="natal-position-heading" aria-hidden="true"><span>Planète</span><span></span><span>Signe</span>'+
      (showDegrees?'<span>Degrés</span>':'')+(h?'<span>Maison</span>':'')+'</div>'+bodyButtons+'</div>'+
      '<p class="natal-position-legend"><span>R</span> — rétrograde'+(uncertain?' · Positions indicatives à midi.':'')+'</p>';
    const houseButtons=h?h.cusps.map((lng,i)=>{
      const [angle,signName]=E.formatSignExact(lng).split(' ');
      return '<button type="button" class="natal-house-chip" data-natal-house="'+(i+1)+'" aria-pressed="'+(natalSelection?.kind==='house'&&Number(natalSelection.id)===i+1)+'" aria-label="'+safe('Maison '+(i+1)+' en '+signName+', '+angle)+'">'+
        '<strong class="natal-house-number">'+roman[i+1]+'</strong>'+
        '<span class="natal-house-sign">'+safe(signName)+'</span>'+
        '<small class="natal-house-angle">'+safe(angle)+'</small></button>';
    }).join(''):'';
    const aspects=filtered.map(a=>
      '<button type="button" class="natal-aspect" data-natal-aspect="'+a.a+'-'+a.b+'" aria-pressed="'+(natalSelection?.kind==='aspect'&&natalSelection.id===a.a+'-'+a.b)+'">'+
      '<span>'+safe(planets[a.a])+' <b>'+a.glyph+'</b> '+safe(planets[a.b])+'</span>'+
      '<span>'+safe(a.aspect)+' · '+safe(E.formatOrbExact(a.orb))+'</span></button>').join('');
    const notice=uncertain?
      '<div class="natal-warning" role="status"><b>Heure de naissance inconnue</b><p>Les positions sont calculées à midi local à titre indicatif. La Lune peut avoir sensiblement changé de place ou de signe pendant la journée. Ascendant et maisons non calculés ; aspects natals à la Lune et transits personnalisés exacts exclus.</p></div>':'';
    // Prioritise understanding: three native anchors and the wheel, with no
    // advanced configuration above the fold. All complex tools remain available
    // on a separate, explicitly named screen.
    // One compact, accessible line: ☉♌︎ | ☾♓︎ | ↑♋︎ (actual signs
    // always come from the astronomical natal chart, never hardcoded).
    const summaryItems=[['Soleil',chart.positions.Sun,'Sun'],['Lune',chart.positions.Moon,'Moon']];
    if(h)summaryItems.push(['Ascendant',h.ascendant,'H1']);
    const quickCards=summaryItems.map(([label,lng,key])=>{
      const isAngle=key==='H1';
      const signIndex=Math.floor(((lng%360)+360)%360/30);
      const glyph=isAngle?'↑':natalGlyphs[key];
      const sign=zodiacSymbols[signIndex]+'\uFE0E';
      const attr=isAngle?'data-natal-house="1"':'data-natal-body="'+key+'"';
      const chosen=natalSelection?.kind===(isAngle?'house':'planet')&&String(natalSelection.id)===(isAngle?'1':key);
      const approx=uncertain&&key==='Moon';
      return '<button type="button" class="natal-summary-item" '+attr+' aria-pressed="'+chosen+'"'+
        ' aria-label="'+safe(label+' en '+zodiacNames[signIndex]+(approx?', position indicative':''))+'">'+
        '<span class="natal-summary-icon" aria-hidden="true">'+glyph+'</span>'+
        '<span class="natal-summary-name">'+safe(label)+'</span>'+
        '<span class="natal-summary-sign" data-element="'+['fire','earth','air','water'][signIndex%4]+'" aria-hidden="true">'+sign+'</span>'+
        '<span class="natal-summary-value">'+safe(zodiacNames[signIndex])+(approx?' ≈':'')+'</span>'+
        '</button>';
    }).join('');
    const contextSheet=natalSelection?
      '<section id="natalSelectionInfo" class="natal-selection natal-context-sheet" role="dialog" aria-modal="false" aria-labelledby="natalContextTitle">'+
      '<div class="natal-context-bar"><h2 id="natalContextTitle">Fiche de lecture</h2>'+
      '<button type="button" data-close-natal-detail="1" aria-label="Fermer la fiche">Fermer <span aria-hidden="true">×</span></button></div>'+
      '<div class="natal-context-content">'+selectedDetail+'</div></section>':'';
    const pageBack='<button type="button" class="natal-back" data-profile-screen="overview" aria-label="Retour à Mon ciel">'+
      '<span aria-hidden="true">←</span><span>Mon ciel</span></button>';
    if(isOverview){
      const homeSvg=svg.replace(/class="natal-wheel([^"]*)"/,(_,rest)=>
        'class="natal-wheel'+rest+'" style="width:100%;min-width:0;max-width:none"');
      const overviewContent='<div class="natal-wheel-viewport" role="region" tabindex="0" aria-label="Roue natale interactive">'+homeSvg+'</div>';
      return '<section class="card natal-card astra-reading-card natal-home" id="natalChart">'+
        '<div class="natal-home-header"><div><h2 class="card-title">Ta carte de naissance</h2>'+
        '<p class="natal-home-subtitle">'+(isTropical?'Tropical':'Sidéral')+'</p></div></div>'+
        (uncertain?notice:'')+
        '<div class="natal-primary-cards'+(h?'':' natal-primary-cards--two')+'" role="group" aria-label="Soleil, Lune et Ascendant en signes astrologiques">'+quickCards+'</div>'+
        overviewContent+renderNatalDistribution(chart)+
        (h?.polarFallback?'<p class="notice">Maisons égales utilisées à cette latitude.</p>':'')+
        '<div class="natal-home-actions natal-home-actions--primary"><button type="button" class="natal-main-action" data-profile-screen="explore"><span class="action-label"><strong>Explorer les positions</strong></span><span class="action-arrow" aria-hidden="true">→</span></button></div>'+
        '<div class="natal-home-actions natal-home-actions--secondary"><button type="button" class="natal-secondary-action" data-explore-transits="1"><span class="action-label"><strong>Comparer deux dates</strong></span><span class="action-arrow" aria-hidden="true">→</span></button></div>'+
        contextSheet+
        '</section>';
    }
    if(isSettings){
      return '<section class="card natal-card astra-reading-card natal-settings" id="natalChart">'+
        '<div class="natal-subpage-heading">'+pageBack+'<h2 class="card-title">Personnaliser la carte</h2>'+
        '</div>'+
        '<div class="natal-settings-controls">'+controls+
        '<details class="natal-more-options astra-disclosure"'+(settingsAdvancedOpen?' open':'')+'><summary>Options avancées</summary><div class="astra-disclosure-body">'+advancedControls+'</div></details></div>'+
        '<details class="natal-preview-disclosure astra-disclosure"'+(settingsPreviewOpen?' open':'')+'><summary>Aperçu de la carte</summary>'+
        '<div class="astra-disclosure-body"><div class="natal-wheel-viewport" role="region" tabindex="0" aria-label="Aperçu de la carte astrologique">'+resized+'</div>'+
        '</div></details>'+
        (transitError?'<p class="notice" role="alert">'+safe(transitError)+'</p>':'')+
        '</section>';
    }
    if(isCompare){
      const contacts=transitSnapshot?.contacts||[];
      const natalDate=displayDate(state.profile.date)+(state.profile.timeKnown!==false&&state.profile.time?' · '+state.profile.time:' · heure inconnue');
      const comparing='<p class="natal-compare-zone"><strong>Naissance</strong> · '+safe(natalDate)+' · '+safe(state.profile.timezone||'')+'</p><div class="natal-transit-time">'+
        '<label for="transitDay">Date du transit<input id="transitDay" type="date" min="1900-01-01" max="2100-12-31" value="'+safe(state.transitDay)+'"></label>'+
        '<label for="transitTime">Heure<input id="transitTime" type="time" value="'+safe(state.transitTime)+'"></label>'+
        '</div><p class="natal-compare-zone">Fuseau utilisé : '+safe(detectedZone)+'</p>';
      const shownContacts=contacts.filter(c=>transitRange==='all'||(
        transitRange==='slow'?slowPlanets.has(c.body):!slowPlanets.has(c.body)));
      const contactList=transitSnapshot?
        '<section class="natal-contact-section"><h3>Liens entre les planètes <span>'+contacts.length+'</span></h3>'+
        '<div class="natal-transit-filters" role="group" aria-label="Vitesse des transits">'+
        [['all','Tous'],['fast','Rapides'],['slow','Lents']].map(([k,label])=>
          '<button type="button" data-transit-range="'+k+'" aria-pressed="'+(transitRange===k)+'" class="'+(transitRange===k?'selected':'')+'">'+label+'</button>').join('')+
        '</div>'+
        (shownContacts.length?'<div class="natal-contact-list">'+shownContacts.map(c=>{
          const key=[c.body,c.natal,c.angle].join('-');
          const active=natalSelection?.kind==='contact'&&natalSelection.id===key;
          const trend={applying:'Appliquant',separating:'Séparant',exact:'Exact',stable:'Sens indéterminé'};
          return '<button type="button" data-transit-contact="'+key+'" aria-pressed="'+
            (active||(natalSelection?.kind==='transit'&&natalSelection.id===c.body))+'"><span>'+
            safe(planets[c.body])+' '+safe(c.glyph)+' '+safe(planets[c.natal])+'</span>'+
            '<small>Orbe '+safe(E.formatOrbExact(c.delta))+' · '+safe(trend[c.trend]||'')+'</small></button>';
        }).join('')+'</div>':'<p class="natal-contact-empty">Aucun contact dans cette catégorie à cet instant.</p>')+
        '</section>':'';
      return '<section class="card natal-card astra-reading-card natal-compare" id="natalChart">'+
        '<div class="natal-subpage-heading">'+pageBack+
        
        '</div>'+comparing+notice+(transitError?'<p class="notice" role="alert">'+safe(transitError)+'</p>':'')+
        '<div class="natal-wheel-viewport" role="region" tabindex="0" aria-label="Roue double, natal et transits">'+resized+'</div>'+
        '<div class="wheel-ring-legend"><span><i class="natal-swatch"></i>Planètes natales</span>'+
        '<span><i class="transit-swatch"></i>Planètes en transit</span></div>'+
        contactList+contextSheet+
        '</section>';
    }
    const sections=[['planets','Planètes'],['houses','Maisons'],['aspects','Aspects']]
      .filter(([id])=>id!=='houses'||h);
    const choice=h?exploreSection:(exploreSection==='houses'?'planets':exploreSection);
    const selector='<div class="natal-explore-tabs" role="group" aria-label="Choisir les informations à explorer">'+
      sections.map(([id,label])=>
        '<button type="button" data-explore-section="'+id+'" aria-pressed="'+(choice===id)+'" class="'+(choice===id?'selected':'')+'">'+label+'</button>').join('')+
      '</div>';
    const matrixDetails=choice==='aspects'?'<details class="natal-matrix-disclosure astra-disclosure"'+(aspectMatrixOpen?' open':'')+'>'+
      '<summary>Comparer les aspects dans un tableau</summary><div class="astra-disclosure-body">'+renderAspectMatrix(chart,filtered)+'</div></details>':'';
    const aspectsList='<section class="natal-explore-list"><h3>Aspects natals</h3>'+
      filterBar+'<div class="natal-aspects">'+(aspects||'<p class="natal-contact-empty">Aucun aspect avec ce filtre.</p>')+'</div>'+
      matrixDetails+'</section>';
    const planetList='<section class="natal-explore-list"><h3>Mes planètes</h3>'+
      planetTable+'</section>';
    const housesList='<section class="natal-explore-list"><h3>Mes maisons</h3>'+
      '<div class="natal-houses">'+houseButtons+'</div></section>';
    const contents=choice==='aspects'?aspectsList:choice==='houses'?housesList:planetList;
    return '<section class="card natal-card astra-reading-card natal-explore" id="natalChart">'+
      '<div class="natal-explore-toolbar" role="group" aria-label="Navigation du thème">'+pageBack+'</div>'+
      notice+selector+'<div id="natalExplorerPanel" class="natal-explorer-panel">'+contents+'</div>'+
      contextSheet+
      (h?.polarFallback?'<p class="notice">À cette latitude, les maisons égales remplacent Placidus.</p>':'')+
      (h?.approximateSidereal?'<p class="tiny">Le zodiaque sidéral utilise ici un ayanamsa Lahiri approximatif.</p>':'')+
      '</section>';
  }

  function appearancePanel(){
    const mode=state.appearance;
    const choices=[['system','Système'],['light','Clair'],['dark','Sombre']];
    return '<section class="astra-settings-group astra-preferences astra-settings-section" aria-labelledby="astraAppearanceTitle">'+
      '<h2 id="astraAppearanceTitle" class="astra-settings-panel-title">Apparence</h2>'+
      '<div class="astra-appearance-options" role="group" aria-label="Thème visuel">'+
      choices.map(([id,label])=>'<button type="button" data-appearance="'+id+
        '" aria-pressed="'+(mode===id)+'" class="'+(mode===id?'selected':'')+'">'+label+'</button>').join('')+
      '</div>'+
      '<h3 class="astra-palette-heading" id="astraPaletteTitle">Couleurs des quatre éléments</h3>'+
      '<div class="astra-palette-options" role="group" aria-labelledby="astraPaletteTitle">'+
      [['classic','Palette 1 · Classique','Feu doré · Air bleu pâle · Eau cyan · Terre brune'],
       ['vivid','Palette 2 · Vive','Feu rouge · Air jaune · Eau bleue · Terre verte']]
       .map(([id,label,description])=>
          '<button type="button" class="astra-palette-choice" data-element-palette="'+id+'" aria-pressed="'+(state.elementPalette===id)+'">'+
          '<span class="astra-palette-samples" aria-hidden="true">'+
          ['fire','air','water','earth'].map(e=>'<i class="astra-palette-swatch" data-element="'+e+'"></i>').join('')+'</span>'+
          '<strong>'+label+'</strong><small>'+description+'</small></button>').join('')+
      '</div>'+
      '<details class="calendar-options astra-disclosure"><summary>Options d’affichage</summary><div class="astra-disclosure-body">'+filters()+'</div></details></section>';
  }
  function diagnosticsPanel(){
    const rows=performanceReport();
    const format=n=>new Intl.NumberFormat('fr-FR',{maximumFractionDigits:1}).format(n);
    return '<section class="astra-settings-group astra-performance astra-settings-section" aria-labelledby="astraPerformanceTitle">'+
      '<h2 id="astraPerformanceTitle" class="astra-settings-panel-title">Diagnostics de performances</h2>'+
      '<p class="tiny">Mesures locales facultatives, conservées uniquement pendant cette session. Aucune donnée personnelle transmise.</p>'+
      '<div class="actions"><button type="button" class="ghost" data-diagnostics-toggle="1" aria-pressed="'+diagnosticsEnabled+'">'+
      (diagnosticsEnabled?'Désactiver les mesures':'Activer les mesures')+'</button>'+
      (diagnosticsEnabled?'<button type="button" class="ghost" data-diagnostics-refresh="1">Actualiser</button>'+
        '<button type="button" class="ghost" data-diagnostics-reset="1">Réinitialiser</button>':'')+'</div>'+
      (diagnosticsEnabled?(rows.length?
        '<div class="astra-performance-scroll astra-table-scroll" role="region" tabindex="0" aria-label="Mesures de performance">'+
        '<table><thead><tr><th scope="col">Opération</th><th scope="col">N</th>'+
        '<th scope="col">Moy.</th><th scope="col">P95</th><th scope="col">Max.</th></tr></thead><tbody>'+
        rows.map(row=>'<tr><th scope="row">'+safe(row.label)+'</th><td>'+row.count+
          '</td><td>'+format(row.mean)+'</td><td>'+format(row.p95)+
          '</td><td>'+format(row.max)+'</td></tr>').join('')+
        '</tbody></table></div><p class="tiny">Durées en millisecondes. P95 sur les 60 dernières mesures par opération. Pour le swipe, 16,7 ms par frame correspond à une cadence JS de 60 Hz ; ce n’est pas une mesure du rendu GPU.</p>'+
        '<button type="button" class="ghost" data-diagnostics-export="1">Exporter les mesures (JSON)</button>'
        :'<p class="tiny" role="status">Aucune mesure pour le moment. Parcours ASTRA, puis reviens ici.</p>')
      :'<p class="tiny">Désactivé par défaut. L’activation peut ajouter un faible coût de mesure.</p>')+
      '<p class="tiny">Rendu = temps JavaScript, hors peinture de l’écran. Interaction = délai jusqu’à la prochaine frame, pas temps d’affichage garanti. Les mesures sont indicatives et dépendent de l’appareil.</p>'+
      '</section>';
  }

  // One shared registry for settings rendering, keyboard navigation and selection.
  const SETTINGS_TABS=[['astrology','Astrologie'],['appearance','Apparence'],['data','Données'],['advanced','Avancé'],['help','Aide']];
  function settingsAstrologyPanel(){
    const choices=(label,key,values,attr)=>'<div class="astra-settings-field"><h4>'+label+'</h4>'+
      '<div class="astra-settings-choices" role="group" aria-label="'+label+'">'+
      values.map(([value,name])=>'<button type="button" class="astra-settings-choice" '+attr+'="'+value+
        '" aria-pressed="'+(key===value)+'">'+name+'</button>').join('')+'</div></div>';
    return '<section class="astra-settings-group"><h3>Astrologie</h3>'+
      '<div class="astra-settings-profile"><strong>'+(state.profile?'Thème natal configuré':'Thème natal non configuré')+'</strong>'+
      '<span>'+(state.profile?safe(state.profile.place?.label||'Informations enregistrées'):'Date, heure et ville de naissance')+'</span>'+
      '<button type="button" class="ghost" data-settings-birth="1">'+(state.profile?'Personnaliser mon thème':'Créer mon thème natal')+'</button></div>'+
      choices('Zodiaque du calendrier et des prévisions',state.mode,[['tropical','Tropical'],['sidereal','Sidéral']], 'data-mode')+
      '<p class="field-help">Ce choix s’applique à Ce jour et Calendrier.</p>'+
      choices('Zodiaque du thème natal',state.natalZodiac,[['tropical','Tropical'],['sidereal','Sidéral']],'data-natal-zodiac')+
      '<p class="field-help">Sidéral Lahiri approximatif ; la carte utilise ce zodiaque.</p>'+
      choices('Degrés des planètes',state.showNatalDegrees?'on':'off',[['off','Masquer'],['on','Afficher']],'data-natal-degrees')+
      '<p class="field-help">Affiche les degrés et minutes dans le tableau des positions. La roue reste épurée.</p>'+
      choices('Système de maisons',state.houseSystem,[['placidus','Placidus'],['equal','Maisons égales'],['whole','Signes entiers']],'data-house-system')+
      '<p class="field-help">Ascendant et maisons disponibles si l’heure de naissance est connue.</p></section>';
  }
  function settingsDataPanel(){
    return '<section class="astra-settings-group"><h3>Données et confidentialité</h3>'+
      '<p>Le profil, le journal et les événements personnels sont stockés localement. Ils peuvent disparaître après une désinstallation.</p>'+
      '<div class="astra-settings-actions"><button type="button" class="ghost" data-export="1">Exporter les données</button>'+
      '<button type="button" class="ghost" data-import="1">Importer une sauvegarde</button></div>'+
      '<input id="importFile" type="file" accept="application/json" hidden>'+
      '<p class="field-help">La sauvegarde JSON contient des données personnelles et n’est pas chiffrée. Conserve-la en lieu sûr. ASTRA ne supprime pas les copies que tu as exportées.</p>'+
      '<div class="astra-settings-danger"><h4>Suppression définitive</h4>'+
      '<p>Efface le thème natal, les événements et toutes les notes de cet appareil.</p>'+
      '<button type="button" class="subnav danger" data-clear="1">Effacer toutes mes données</button></div></section>';
  }
  function settingsAdvancedPanel(){
    return diagnosticsPanel()+
      '<details class="calculation-details astra-disclosure"><summary>Limites et précision des calculs</summary>'+
      '<div class="astra-disclosure-body"><p>Vérifie les villes homonymes et les frontières historiques. Les fuseaux anciens dépendent des archives disponibles sur ton appareil. Lahiri sidéral est approximatif. Près des pôles, les maisons égales peuvent remplacer Placidus.</p></div></details>';
  }
  function settingsHelpPanel(){
    return '<section class="astra-settings-group"><h3>Aide</h3>'+solarCalendarExplanation()+
      '<details class="natal-glossary astra-disclosure"><summary>Comprendre les mots astrologiques</summary>'+
        '<div class="astra-disclosure-body"><dl><dt>Planète</dt><dd>Corps céleste représenté à sa position dans le zodiaque.</dd>'+
        '<dt>Signe</dt><dd>L’un des douze secteurs de 30° du zodiaque utilisé.</dd>'+
        '<dt>Maison</dt><dd>Division de la carte selon l’heure et le lieu de naissance.</dd>'+
        '<dt>Aspect</dt><dd>Angle mesuré entre deux positions planétaires.</dd>'+
        '<dt>Orbe</dt><dd>Écart entre un angle exact et l’angle mesuré.</dd>'+
        '<dt>Transit</dt><dd>Position planétaire à une autre date, comparée à ta naissance.</dd>'+
        '</dl><p class="tiny">Les interprétations astrologiques sont symboliques, non scientifiquement prédictives.</p></div></details>'+
      '</section>';
  }
  function renderGlobalSettings(){
    const dlg=$('astraSettingsDialog');if(!dlg)return;
    const tabs=SETTINGS_TABS;
    const active=globalSettingsSection;
    const views={astrology:settingsAstrologyPanel,appearance:appearancePanel,data:settingsDataPanel,advanced:settingsAdvancedPanel,help:settingsHelpPanel};
    dlg.innerHTML='<div class="astra-settings-chrome"><header class="astra-settings-head"><div><p class="astra-settings-kicker">ASTRA</p>'+
      '<h2 id="astraSettingsTitle">Paramètres</h2></div>'+
      '<button type="button" class="astra-settings-close" data-settings-close="1" aria-label="Fermer les paramètres">Fermer ×</button></header>'+
      '<nav class="astra-settings-tabs" role="tablist" aria-label="Rubriques des paramètres">'+
      tabs.map(([id,name])=>'<button type="button" role="tab" id="astraSettingsTab-'+id+'" data-settings-section="'+id+
        '" aria-selected="'+(active===id)+'" aria-controls="astraSettingsPanel" tabindex="'+(active===id?'0':'-1')+'">'+name+'</button>').join('')+
      '</nav></div><div class="astra-settings-body" role="tabpanel" id="astraSettingsPanel" tabindex="0" aria-labelledby="astraSettingsTab-'+active+'">'+views[active]()+'</div>';
  }
  function updateGlobalSettings(focus){
    const dlg=$('astraSettingsDialog');if(!dlg?.open)return;
    const previousScroll=dlg.scrollTop;
    const previousSection=dlg.querySelector('[role="tab"][aria-selected="true"]')?.dataset.settingsSection;
    renderGlobalSettings();dlg.scrollTop=previousSection===globalSettingsSection?previousScroll:0;
    if(focus)dlg.querySelector(focus)?.focus({preventScroll:true});
  }
  function profile() {
    const d=draft(),place=placeSearch.selected;
    const birthCityError=birthValidation?.field==='birthCity'?birthValidation:
      placeSearch.error?{field:'birthCity',message:placeSearch.error}:null;
    let chart=null;
    const natalStart=diagnosticsEnabled&&state.profile?perfClock():0;
    let natalCached=false;
    try {
      if(state.profile&&E){
        const key=JSON.stringify([state.profile,state.natalZodiac,state.houseSystem]);
        natalCached=natalCache.has(key);
        chart=natalCache.get(key);
        if(!chart){
          chart=E.natalChart(state.profile,state.natalZodiac,state.houseSystem);
          natalCache.set(key,chart);
          if(natalCache.size>4)natalCache.delete(natalCache.keys().next().value);
        }
      }
    }catch(err){ /* Les anciennes sauvegardes peuvent être incomplètes. */ }
    if(natalStart)recordPerformance(natalCached?'Natal · cache':'Natal · calcul',perfClock()-natalStart);
    const foldPicker=placeSearch.needFold&&d.timeKnown?`<div class="field"><label for="fold">Cette heure locale a existé deux fois</label><select id="fold" name="fold" required${validationAttrs('fold',birthValidation)}><option value="">Choisir l’occurrence</option><option value="0" ${d.fold===0?'selected':''}>Première occurrence (avant le retour à l’heure d’hiver)</option><option value="1" ${d.fold===1?'selected':''}>Deuxième occurrence (après le retour à l’heure d’hiver)</option></select>${validationMessage('fold',birthValidation)}<p class="field-help">Ce cas rare ne peut pas être déduit de la ville et de l’heure seules. Consulte l’heure indiquée sur l’acte de naissance.</p></div>`:'';
    const showSettings=!chart||profileScreen==='settings';
    return (showSettings
      ? header(chart?'Personnaliser mon thème':'Créer mon thème natal')
      : header(profileScreen==='explore'?'Explorer les positions':
          profileScreen==='compare'?'Comparer deux dates':
          'Mon ciel'))+
      (!showSettings&&chart?renderNatalChart(chart):'')+
      (showSettings?
      `<section class="card astra-reading-card astra-birth-settings"><h2 class="card-title">Tes informations de naissance</h2><form id="birthForm" novalidate><div class="field-grid"><div class="field"><label for="birthDate">Date de naissance</label><input required type="date" id="birthDate" name="date" min="1900-01-01" max="2100-12-31" value="${safe(d.date)}"${validationAttrs('birthDate',birthValidation)}>${validationMessage('birthDate',birthValidation)}</div><div class="field"><label for="birthTime">Heure de naissance</label><input ${d.timeKnown?'required':''} type="time" id="birthTime" name="time" value="${safe(d.time)}" ${d.timeKnown?'':'disabled'}${validationAttrs('birthTime',birthValidation)}>${validationMessage('birthTime',birthValidation)}</div></div>`+
      `<label class="unknown-time-toggle" for="unknownBirthTime"><input type="checkbox" id="unknownBirthTime" name="unknownBirthTime" ${d.timeKnown?'':'checked'}> Je ne connais pas l’heure</label><p class="field-help">Sans heure, ASTRA ne calcule pas l’Ascendant ni les maisons. Tu peux continuer.</p>`+
      `<div class="field"><label for="birthCity">Ville de naissance</label><div class="astra-city-picker" data-city-picker="birth"><div class="city-search"><input required type="search" autocomplete="off" id="birthCity" name="city" role="combobox" aria-autocomplete="list" aria-haspopup="listbox" aria-expanded="false" aria-controls="birthCityOptions" aria-describedby="birthCityStatus${birthCityError?' birthCityError':''}" placeholder="Choisir ou rechercher une ville…" value="${safe(d.city)}"${validationAttrs('birthCity',birthCityError)}></div><div class="astra-city-menu" id="birthCityOptions" role="listbox" aria-label="Villes proposées" hidden></div><p class="astra-city-status" id="birthCityStatus" role="status" aria-live="polite"></p></div><p class="field-help">Sélectionne une ville dans les suggestions.</p></div>`+
      `${validationMessage('birthCity',birthCityError)}`+
      `${place?`<div class="city-confirmed" role="status"><b>Ville confirmée · ${safe(place.label)}</b><details class="city-technical astra-disclosure"><summary>Voir le fuseau et les coordonnées</summary><div class="astra-disclosure-body"><p>${safe(offsetDescription(d,place))}</p><small>Coordonnées calculées · ${place.latitude.toFixed(4)}°, ${place.longitude.toFixed(4)}°</small></div></details></div>`:'<p class="city-unselected">Sélectionne une ville pour continuer.</p>'}`+
      `${foldPicker}<details class="calculation-details astra-disclosure"><summary>Comment les calculs fonctionnent-ils ?</summary><div class="astra-disclosure-body"><p class="field-help"><strong>Orbes automatiques.</strong> ASTRA adapte la marge à la planète et à l’aspect. Les instants exacts sont calculés séparément dans le calendrier.</p></div></details><button class="primary full" type="submit">Calculer mon thème natal</button></form>`+
      `<p class="tiny">Recherche de villes fournie par <a href="https://open-meteo.com/" rel="noopener noreferrer">Open-Meteo / GeoNames</a>. Le nom de ville recherché et les paramètres de recherche sont transmis au fournisseur, qui reçoit aussi les informations réseau habituelles (dont l’adresse IP). Le profil natal et le journal ne sont pas envoyés par cette recherche. Les calculs restent sur ton appareil, même hors connexion. Les règles historiques sont celles de la base de fuseaux disponible sur l’appareil.</p></section>`+
      (chart?renderNatalChart(chart):''):'');
  }
  function render() {
    const renderStart=diagnosticsEnabled?perfClock():0;
    renderedEvents=[];
    $('app').innerHTML=({today,calendar,journal,profile})[activeTab]();
    if(activeTab==='profile')renderCityMenu('birth');
    if(activeTab==='calendar'){
      const dlg=personalEditor!==null?$('personalEventDialog'):$('calendarDayDialog');
      if(dlg?.showModal&&!dlg.open)dlg.showModal();
    }
    if(pendingDayFocus){
      const dayButton=$('app').querySelector('[data-day="'+pendingDayFocus+'"]');
      if(dayButton){dayButton.focus({preventScroll:true});if(!busy)pendingDayFocus=null;}
    }
    if(pendingPageFocus){
      const pageHeading=$('app').querySelector('h1.page-title');
      if(pageHeading){pageHeading.focus({preventScroll:true});if(!busy)pendingPageFocus=false;}
    }
    // Renders can detach a focused input without firing focusout.
    syncKeyboardVisibility();
    document.querySelectorAll('[data-tab]').forEach(button=>{
      const active=button.dataset.tab===activeTab;
      button.classList.toggle('active',active);
      button.setAttribute('aria-current',active?'page':'false');
    });
    const heading=$('app').querySelector('h1.page-title');
    if(heading)document.title=heading.textContent+' · ASTRA';
    restoreRouteScroll();
    if(diagnosticsEnabled)recordPerformance('Rendu JS · '+activeTab,perfClock()-renderStart);
  }
  function go(tab) {
    if(tab==='month')tab='calendar';
    if(!['today','calendar','journal','profile'].includes(tab))return;
    if(tab===activeTab&&!natalSelection&&!calendarInterval&&!calendarSheet&&personalEditor===null&&!openDetail&&
      (tab!=='profile'||profileScreen===(state.profile?'overview':'settings'))&&
      (tab!=='today'||(selected===isoDay(new Date())&&!todayExpanded)))return;
    rememberRouteScroll();
    if(tab==='journal'&&activeTab!=='journal')journalOrigin={tab:activeTab==='calendar'?'calendar':'today',day:selected};
    if($('birthForm'))captureBirthForm();
    // Ce jour is anchored to the present. Calendar remains the date-browsing destination.
    let needsRefresh=false;
    if(tab==='today'){
      const now=isoDay(new Date());
      const [yy,mm]=now.split('-').map(Number);
      needsRefresh=month.getFullYear()!==yy||month.getMonth()!==mm-1||!result;
      selected=now;
      month=new Date(yy,mm-1,1);
      todayExpanded=false;
    }
    activeTab=tab;
    natalSelection=null;calendarInterval=null;calendarSheet=false;personalEditor=null;
    pendingPageFocus=true;
    if(tab==='profile')profileScreen=state.profile?'overview':'settings';
    openDetail=null;
    requestRouteScroll();
    if(needsRefresh)refresh();else render();
    writeBrowserRoute('push');
    $('app').querySelector('h1.page-title')?.focus({preventScroll:true});
  }
  function returnFromJournal(){
    const origin=journalOrigin||{tab:'today',day:isoDay(new Date())};
    journalOrigin=null;applyBrowserRoute(origin);writeBrowserRoute('replace');
  }
  let pendingMonthKey=null;
  function refresh() {
    const key=state.profile?JSON.stringify([state.profile,state.mode,state.orb,month.getFullYear(),month.getMonth()]):null;
    // Keep an identical request in flight; only update the current route.
    if(key&&busy&&pendingMonthKey===key){render();return;}
    const token=++calcToken;
    pendingMonthKey=null;error='';
    if(!state.profile){result=null;busy=false;render();return;}
    const calcStart=diagnosticsEnabled?perfClock():0;
    if(cache.has(key)){
      result=cache.get(key);busy=false;
      if(diagnosticsEnabled)recordPerformance('Mois · cache',perfClock()-calcStart);
      render();return;
    }
    const requestedProfile=state.profile,requestedMode=state.mode;
    const year=month.getFullYear(),monthNumber=month.getMonth()+1;
    pendingMonthKey=key;result=null;busy=true;render();
    setTimeout(()=>{
      if(token!==calcToken)return; // Do not calculate obsolete requests.
      try {
        if(!E)throw new Error('Moteur astronomique indisponible');
        const started=diagnosticsEnabled?perfClock():0;
        const data=E.calculateMonth(requestedProfile,year,monthNumber,requestedMode,'auto');
        cache.set(key,data);if(cache.size>4)cache.delete(cache.keys().next().value);
        if(diagnosticsEnabled)recordPerformance('Mois · calcul',perfClock()-started);
        result=data;
      } catch(e){error=e?.message||'Calcul impossible';}
      finally{if(token===calcToken){pendingMonthKey=null;busy=false;render();}}
    },30);
  }
  function selectDay(day){
    selected=day;openDetail=null;journalDraft=null;todayExpanded=false;
    const [year,mon]=day.split('-').map(Number);
    if(year!==month.getFullYear()||mon!==month.getMonth()+1){month=new Date(year,mon-1,1);refresh();}
    else render();
    writeBrowserRoute('replace');
  }
  // Samsung system back / Android gesture back should navigate ASTRA, not
  // close the app while a sheet or subpage is still open.
  window.ASTRA_HANDLE_BACK=()=>{
    if(storageStopped||localState.hasPending())return true;
    if($('astraSettingsDialog')?.open){$('astraSettingsDialog').close();return true;}
    if(activeTab==='profile'&&natalSelection){
      $('app').querySelector('[data-close-natal-detail]')?.click();
      return true;
    }
    if(personalEditor!==null){personalEditor=null;pendingDayFocus=selected;render();return true;}
    if(calendarSheet){calendarSheet=false;calendarInterval=null;pendingDayFocus=selected;render();return true;}
    if(openDetail){openDetail=null;render();return true;}
    if(activeTab==='profile'&&profileScreen!=='overview'&&state.profile){
      captureBirthForm();rememberRouteScroll();profileScreen='overview';natalSelection=null;
      requestRouteScroll();render();writeBrowserRoute('replace');$('app').querySelector('h1.page-title')?.focus({preventScroll:true});
      return true;
    }
    if(activeTab==='journal'){returnFromJournal();return true;}
    if(activeTab!=='today'){go('today');return true;}
    return false;
  };
  const isTypingField=element=>element?.matches?.(
    'textarea,input:not([type="checkbox"]):not([type="range"]):not([type="file"]),select'
  )||false;
  // Hide navigation ONLY when an on-screen keyboard actually reduces the
  // visual viewport. Focus alone also occurs with hardware keyboards or
  // while browsing the journal; in that case navigation must stay available.
  const visibleHeight=()=>Math.min(window.innerHeight,window.visualViewport?.height||window.innerHeight);
  const keyboardGeometry={baseline:visibleHeight(),width:window.innerWidth,
    landscape:window.innerWidth>window.innerHeight};
  function syncKeyboardVisibility(){
    const height=visibleHeight(),width=window.innerWidth;
    const landscape=width>window.innerHeight;
    if(landscape!==keyboardGeometry.landscape||Math.abs(width-keyboardGeometry.width)>80){
      keyboardGeometry.baseline=height;
    }
    keyboardGeometry.width=width;keyboardGeometry.landscape=landscape;
    const focused=isTypingField(document.activeElement);
    if(focused)keyboardGeometry.baseline=Math.max(keyboardGeometry.baseline,height);
    else keyboardGeometry.baseline=height;
    document.body.classList.toggle('astra-input-active',
      focused&&keyboardGeometry.baseline-height>110);
  }
  document.addEventListener('focusin',syncKeyboardVisibility);
  document.addEventListener('focusout',()=>requestAnimationFrame(syncKeyboardVisibility));
  window.visualViewport?.addEventListener('resize',syncKeyboardVisibility);
  window.addEventListener('resize',syncKeyboardVisibility);
  const globalSettingsDialog=$('astraSettingsDialog');
  let restoreSettingsTriggerFocus=true;
  $('settingsButton')?.addEventListener('click',()=>{
    if(globalSettingsDialog.open)return;
    captureBirthForm();renderGlobalSettings();globalSettingsDialog.showModal();
    $('settingsButton')?.setAttribute('aria-expanded','true');
    globalSettingsDialog.querySelector('[data-settings-section="'+globalSettingsSection+'"]')?.focus({preventScroll:true});
  });
  globalSettingsDialog.addEventListener('close',()=>{
    $('settingsButton')?.setAttribute('aria-expanded','false');
    if(restoreSettingsTriggerFocus)$('settingsButton')?.focus({preventScroll:true});
    restoreSettingsTriggerFocus=true;
  });
  globalSettingsDialog.addEventListener('keydown',e=>{
    const tab=e.target.closest('[role="tab"][data-settings-section]');
    if(!tab||!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;
    e.preventDefault();
    const sections=SETTINGS_TABS.map(([id])=>id);
    const ix=sections.indexOf(globalSettingsSection);
    globalSettingsSection=e.key==='Home'?sections[0]:e.key==='End'?sections[sections.length-1]:
      sections[(ix+(e.key==='ArrowRight'?1:-1)+sections.length)%sections.length];
    updateGlobalSettings('[data-settings-section="'+globalSettingsSection+'"]');
  });
  // Shared touch contract: one finger, locked axis, deliberate displacement.
  // Scrolling and editable/zoomable regions retain their native behavior.
  function swipeAxis(dx,dy){
    if(Math.max(Math.abs(dx),Math.abs(dy))<12)return null;
    if(Math.abs(dx)>1.5*Math.abs(dy))return 'horizontal';
    if(Math.abs(dy)>1.5*Math.abs(dx))return 'vertical';
    return 'ambiguous';
  }
  function swipeStep(axis,dx,dy){
    if(axis==='horizontal'&&Math.abs(dx)>=64&&Math.abs(dx)>1.5*Math.abs(dy))return dx<0?1:-1;
    if(axis==='vertical'&&dy>=64&&dy>1.5*Math.abs(dx))return 1;
    return 0;
  }
  // A single compositor-driven motion contract for horizontal swipes.
  // Navigation itself remains synchronous; no route changes depend on animation.
  function swipeDisplacement(dx,limit,allowed=true){
    const magnitude=Math.abs(dx);
    return Math.sign(dx)*Math.min(limit,magnitude*(allowed?0.8:0.22));
  }
  function swipeMotion(root,action){
    if(action.expected!=='horizontal')return null;
    const surface=action.surface||(()=>root);
    const reduced=()=>typeof window!=='undefined'&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const element=surface();
    if(!element?.animate||reduced())return null;
    const limit=Math.max(24,Math.min(120,element.clientWidth*0.30));
    let dragAnimation=null,offset=0;
    const frame=x=>({transform:'translate3d('+x+'px,0,0)'});
    function reset(){dragAnimation?.cancel();dragAnimation=null;}
    return {
      drag(dx,allowed){
        if(reduced()){reset();offset=0;return;}
        offset=swipeDisplacement(dx,limit,allowed);
        if(!dragAnimation){
          dragAnimation=element.animate([frame(-limit),frame(limit)],{duration:1000,fill:'both'});
          dragAnimation.pause();
        }
        dragAnimation.currentTime=(offset+limit)/(2*limit)*1000;
      },
      cancel(){reset();},
      settle(step){
        reset();
        if(reduced())return null;
        const next=surface();
        if(!next?.animate||!next.isConnected)return null;
        const from=step?step*Math.min(limit,72):offset;
        if(!from)return null;
        // A small overshoot gives a spring-like return without moving the navbar.
        const animation=next.animate([frame(from),{...frame(-from*0.045),offset:0.78},frame(0)],
          {duration:step?240:200,easing:'cubic-bezier(0.22,0.75,0.25,1)'});
        if(typeof observeSwipeFrames==='function')observeSwipeFrames(animation);
        return animation;
      }
    };
  }
  function bindSwipe(root,resolve){
    let start=null,settling=null;
    function abandon(animate=false){
      const gesture=start;start=null;
      if(!gesture?.motion)return;
      if(animate&&gesture.valid())settling=gesture.motion.settle(0);
      else gesture.motion.cancel();
    }
    root.addEventListener('touchstart',e=>{
      abandon();
      settling?.cancel();settling=null;
      if(e.touches.length!==1||e.target.closest('input,textarea,select,label,[contenteditable],.astra-table-scroll,.astra-performance-scroll,.natal-wheel-viewport,.natal-matrix-scroll'))return;
      const action=resolve(e.target);
      if(!action)return;
      const t=e.touches[0];
      start={...action,id:t.identifier,x:t.clientX,y:t.clientY,axis:null,motion:swipeMotion(root,action)};
    },{passive:true});
    root.addEventListener('touchmove',e=>{
      if(!start)return;
      if(e.touches.length!==1||e.touches[0].identifier!==start.id||!start.valid()){abandon();return;}
      const t=e.touches[0],dx=t.clientX-start.x,dy=t.clientY-start.y;
      start.axis=start.axis||swipeAxis(dx,dy);
      if(start.axis&&start.axis!==start.expected){abandon();return;}
      if(start.axis===start.expected&&(start.expected==='horizontal'||dy>0)&&e.cancelable)e.preventDefault();
      if(start.axis==='horizontal')start.motion?.drag(dx,start.canStep?.(dx<0?1:-1)!==false);
    },{passive:false});
    root.addEventListener('touchcancel',()=>{abandon(true);},{passive:true});
    root.addEventListener('touchend',e=>{
      const gesture=start;
      if(!gesture||e.touches.length||!gesture.valid()){abandon();return;}
      const t=Array.from(e.changedTouches).find(t=>t.identifier===gesture.id);
      if(!t){abandon(true);return;}
      const dx=t.clientX-gesture.x,dy=t.clientY-gesture.y;
      const axis=gesture.axis||swipeAxis(dx,dy);
      if(axis!==gesture.expected){abandon(true);return;}
      const step=swipeStep(axis,dx,dy);
      if(!step||gesture.canStep?.(step)===false){abandon(true);return;}
      if(e.cancelable)e.preventDefault();
      start=null;
      gesture.motion?.cancel();
      gesture.run(step);
      settling=gesture.motion?.settle(step)||null;
    },{passive:false});
  }
  function dismissSwipe(target){
    if(!window.matchMedia('(max-width:799px)').matches||target.closest('button,a,summary'))return null;
    const head=target.closest('.astra-personal-dialog-head,.natal-context-bar,.astra-settings-head');
    if(!head)return null;
    const close=head.querySelector('[data-personal-close],[data-calendar-sheet-close],[data-close-natal-detail],[data-settings-close]');
    if(!close)return null;
    return {expected:'vertical',valid:()=>close.isConnected,run:()=>close.click()};
  }
  bindSwipe(globalSettingsDialog,target=>{
    const dismiss=dismissSwipe(target);if(dismiss)return dismiss;
    if(!target.closest('.astra-settings-body'))return null;
    const section=globalSettingsSection;
    return {expected:'horizontal',surface:()=>globalSettingsDialog.querySelector('.astra-settings-body'),
      canStep:step=>Boolean(SETTINGS_TABS[SETTINGS_TABS.findIndex(([id])=>id===section)+step]),
      valid:()=>globalSettingsDialog.open&&section===globalSettingsSection,run:step=>{
      const index=SETTINGS_TABS.findIndex(([id])=>id===section),next=SETTINGS_TABS[index+step];
      if(!next)return;
      globalSettingsSection=next[0];
      updateGlobalSettings('[data-settings-section="'+globalSettingsSection+'"]');
    }};
  });
  // Main pages follow the order of the visible bottom navigation.
  // Secondary routes (journal, explorer, comparison and birth settings)
  // retain their dedicated back action instead of jumping to another tab.
  function adjacentPage(pages,tab,step){
    const index=pages.indexOf(tab);
    if(index<0||![-1,1].includes(step))return null;
    return pages[index+step]||null;
  }
  function mainPageSwipe(tab){
    if(tab==='profile'&&profileScreen!=='overview')return null;
    const pages=Array.from(document.querySelectorAll('.bottom-nav [data-tab]'),b=>b.dataset.tab);
    if(!pages.includes(tab))return null;
    return {expected:'horizontal',canStep:step=>Boolean(adjacentPage(pages,tab,step)),valid:()=>activeTab===tab&&
      (tab!=='profile'||profileScreen==='overview')&&!globalSettingsDialog.open&&
      !calendarSheet&&personalEditor===null&&!natalSelection&&!openDetail,
      run:step=>{
        const next=adjacentPage(pages,tab,step);
        if(next)go(next);
      }};
  }
  bindSwipe($('app'),target=>{
    const dismiss=dismissSwipe(target);if(dismiss)return dismiss;
    if(globalSettingsDialog.open||calendarSheet||personalEditor!==null||natalSelection||openDetail)return null;
    const tab=activeTab,day=selected;
    if(tab==='calendar'&&target.closest('.astra-calendar-board')){
      return {expected:'horizontal',surface:()=>$('app').querySelector('.astra-calendar-board'),
        valid:()=>activeTab===tab&&selected===day&&!calendarSheet&&!personalEditor,
        run:step=>$('app').querySelector('[data-month="'+step+'"]')?.click()};
    }
    if(tab==='today'&&target.closest('.astra-week,.astra-day-hero')){
      // Only the date menu moves; the rest of the daily screen stays still.
      return {expected:'horizontal',surface:()=>$('app').querySelector('.astra-week-days'),
        valid:()=>activeTab===tab&&selected===day,
        run:step=>selectDay(shiftDay(day,step))};
    }
    if(tab==='journal'&&target.closest('#journalEditorTitle')){
      return {expected:'horizontal',surface:()=>$('app').querySelector('#journalEditorTitle'),
        valid:()=>activeTab===tab&&selected===day,
        run:step=>$('app').querySelector('[data-offset="'+step+'"]')?.click()};
    }
    // Local gestures have priority. Elsewhere, swipe between main tabs.
    return mainPageSwipe(tab);
  });
  document.querySelectorAll('[data-tab]').forEach(b=>b.addEventListener('click',()=>go(b.dataset.tab)));
  // Samples user interactions from click dispatch to the next animation frame.
  // The callback is before paint: this is a frame-delay proxy, not paint latency.
  $('app').addEventListener('click',()=>{
    if(!diagnosticsEnabled||!window.requestAnimationFrame)return;
    const start=perfClock();
    window.requestAnimationFrame(()=>recordPerformance('Interaction · prochaine frame',perfClock()-start));
  },true);
  document.addEventListener('click',async event=>{
    const matrixSummary=event.target.closest('.natal-matrix-disclosure > summary');
    if(matrixSummary){aspectMatrixOpen=!matrixSummary.parentElement.open;return;}
    const previewSummary=event.target.closest('.natal-preview-disclosure > summary');
    if(previewSummary){settingsPreviewOpen=!previewSummary.parentElement.open;return;}
    const advancedSummary=event.target.closest('.natal-more-options > summary');
    if(advancedSummary){settingsAdvancedOpen=!advancedSummary.parentElement.open;return;}
    const button=event.target.closest('button, [role="button"][data-natal-body], [role="button"][data-natal-house], [role="button"][data-transit-body]');if(!button)return;
    const a=button.dataset;
    if(a.settingsClose){globalSettingsDialog.close();return;}
    if(a.settingsSection){
      if(!SETTINGS_TABS.some(([id])=>id===a.settingsSection))return;
      globalSettingsSection=a.settingsSection;
      updateGlobalSettings('[data-settings-section="'+globalSettingsSection+'"]');return;
    }
    if(a.settingsBirth){
      restoreSettingsTriggerFocus=false;globalSettingsDialog.close();
      applyBrowserRoute({tab:'profile',screen:'settings'});
      writeBrowserRoute('replace');
      $('app').querySelector('h1.page-title')?.focus({preventScroll:true});return;
    }
    if(a.todayExpand){
      todayExpanded=!todayExpanded;
      render();
      $('app').querySelector('[data-today-expand]')?.focus({preventScroll:true});
      return;
    }
    if(a.elementPalette){
      if(!['classic','vivid'].includes(a.elementPalette))return;
      captureBirthForm();state.elementPalette=a.elementPalette;persist();applyElementPalette();render();
      updateGlobalSettings('[data-element-palette="'+a.elementPalette+'"]');
      return;
    }
    if(a.natalDegrees){
      if(!['on','off'].includes(a.natalDegrees))return;
      captureBirthForm();state.showNatalDegrees=a.natalDegrees==='on';persist();render();
      updateGlobalSettings('[data-natal-degrees="'+a.natalDegrees+'"]');return;
    }
    if(a.appearance){
      if(!['system','light','dark'].includes(a.appearance))return;
      captureBirthForm();state.appearance=a.appearance;persist();applyAppearance();render();
      updateGlobalSettings('[data-appearance="'+a.appearance+'"]');
      return;
    }
    if(a.diagnosticsToggle){
      captureBirthForm();diagnosticsEnabled=!diagnosticsEnabled;render();
      updateGlobalSettings('[data-diagnostics-toggle]');
      return;
    }
    if(a.diagnosticsReset){
      captureBirthForm();performanceSamples.clear();render();
      updateGlobalSettings('[data-diagnostics-reset]');
      return;
    }
    if(a.diagnosticsRefresh){
      captureBirthForm();render();
      updateGlobalSettings('[data-diagnostics-refresh]');
      return;
    }
    if(a.diagnosticsExport){
      const report={format:'astra-performance-v1',units:'ms',sampleLimit:60,metrics:performanceReport()};
      const blob=new Blob([JSON.stringify(report,null,2)],{type:'application/json'});
      const url=URL.createObjectURL(blob),link=document.createElement('a');
      link.href=url;link.download='ASTRA-performances.json';link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1500);
      return;
    }
    if(a.weekShift){selectDay(shiftDay(selected,Number(a.weekShift)));return;}
    if(a.lunarDay){selectDay(a.lunarDay);go('calendar');return;}
    if(a.monthOpenDay){calendarInterval=null;calendarSheet=true;personalEditor=null;selectDay(a.monthOpenDay);return;}
    if(a.resetToday){selectDay(isoDay(new Date()));return;}
    if(a.exploreSection){
      if(!['planets','houses','aspects'].includes(a.exploreSection))return;
      if(a.exploreSection==='houses'&&state.profile?.timeKnown===false)return;
      exploreSection=a.exploreSection;natalSelection=null;render();
      if(event.detail===0)$('app').querySelector('[data-explore-section="'+exploreSection+'"]')?.focus({preventScroll:true});
      return;
    }
    if(a.distributionGroup){
      const group=a.distributionGroup,key=a.distributionKey;
      const valid=group==='elements'?['fire','earth','air','water']:
        group==='modalities'?['cardinal','fixed','mutable']:[];
      if(!valid.includes(key))return;
      natalDistributionOpen[group]=natalDistributionOpen[group]===key?null:key;
      renderKeepingWheelPosition();
      $('natalChart')?.querySelector('[data-distribution-group="'+group+'"][data-distribution-key="'+key+'"]')?.focus({preventScroll:true});
      return;
    }
    if(a.closeNatalDetail){
      const previous=natalSelection;
      natalSelection=null;renderKeepingWheelPosition();
      if(previous){
        const attr=previous.kind==='planet'?'data-natal-body':previous.kind==='house'?'data-natal-house':
          previous.kind==='transit'?'data-transit-body':previous.kind==='contact'?'data-transit-contact':'data-natal-aspect';
        const targets=Array.from($('natalChart')?.querySelectorAll('['+attr+'="'+previous.id+'"]')||[]);
        const target=targets[natalTriggerIndex];
        if(target?.getClientRects().length)target.focus({preventScroll:true});
        else for(const item of targets){if(item.getClientRects().length){item.focus({preventScroll:true});break;}}
      }
      return;
    }
    if(a.profileScreen){
      if(!['overview','explore','compare','settings'].includes(a.profileScreen))return;
      captureBirthForm();rememberRouteScroll();
      profileScreen=state.profile?a.profileScreen:'settings';
      if(profileScreen==='explore'){exploreSection='planets';}
      natalSelection=null;requestRouteScroll();render();
      writeBrowserRoute('push');
      $('app').querySelector('h1.page-title')?.focus({preventScroll:true});
      return;
    }
    if(a.exploreTransits){
      captureBirthForm();rememberRouteScroll();profileScreen='compare';
      natalSelection=null;requestRouteScroll();render();writeBrowserRoute('push');
      $('app').querySelector('h1.page-title')?.focus({preventScroll:true});return;
    }
    if(a.natalView){captureBirthForm();state.natalView=a.natalView==='complete'?'complete':'essential';persist();render();if(event.detail===0)$('app').querySelector('[data-natal-view="'+a.natalView+'"]')?.focus({preventScroll:true});return;}
    if(a.natalZodiac){captureBirthForm();state.natalZodiac=a.natalZodiac==='sidereal'?'sidereal':'tropical';natalSelection=null;persist();render();updateGlobalSettings('[data-natal-zodiac="'+a.natalZodiac+'"]');return;}
    if(a.natalAspectFilter){captureBirthForm();state.natalAspectFilter=a.natalAspectFilter;natalSelection=null;persist();render();if(event.detail===0)$('app').querySelector('[data-natal-aspect-filter="'+a.natalAspectFilter+'"]')?.focus({preventScroll:true});return;}
    if(a.houseSystem){
      if(!['placidus','equal','whole'].includes(a.houseSystem))return;
      captureBirthForm();state.houseSystem=a.houseSystem;natalSelection=null;persist();render();
      updateGlobalSettings('[data-house-system="'+a.houseSystem+'"]');
      return;
    }
    if(a.wheelLayout){
      if(!['natal','double'].includes(a.wheelLayout))return;
      captureBirthForm();state.wheelLayout=a.wheelLayout;natalSelection=null;persist();render();
      if(event.detail===0)$('app').querySelector('[data-wheel-layout="'+a.wheelLayout+'"]')?.focus({preventScroll:true});
      return;
    }
    if(a.natalZoom){
      const adjustment=a.natalZoom==='reset'?1:Math.max(1,Math.min(2,Math.round((state.natalZoom+Number(a.natalZoom))*4)/4));
      if(!Number.isFinite(adjustment))return;
      const before=$('natalChart')?.querySelector('.natal-wheel-viewport');
      const cx=before?.scrollWidth?(before.scrollLeft+before.clientWidth/2)/before.scrollWidth:0.5;
      const cy=before?.scrollHeight?(before.scrollTop+before.clientHeight/2)/before.scrollHeight:0.5;
      captureBirthForm();state.natalZoom=adjustment;persist();render();
      const after=$('natalChart')?.querySelector('.natal-wheel-viewport');
      if(after){
        after.scrollLeft=Math.max(0,cx*after.scrollWidth-after.clientWidth/2);
        after.scrollTop=Math.max(0,cy*after.scrollHeight-after.clientHeight/2);
      }
      $('app').querySelector('[data-natal-zoom="'+a.natalZoom+'"]')?.focus({preventScroll:true});
      return;
    }
    if(a.transitRange){
      if(!['all','fast','slow'].includes(a.transitRange))return;
      transitRange=a.transitRange;natalSelection=null;render();
      $('app').querySelector('[data-transit-range="'+a.transitRange+'"]')?.focus({preventScroll:true});
      return;
    }
    if(a.transitContact){natalChoose('contact',a.transitContact,event.detail===0,button);return;}
    if(a.transitBody){natalChoose('transit',a.transitBody,event.detail===0,button);return;}
    if(a.natalAspect){natalChoose('aspect',a.natalAspect,event.detail===0,button);return;}
    if(a.natalBody){natalChoose('planet',a.natalBody,event.detail===0,button);return;}
    if(a.natalHouse){natalChoose('house',Number(a.natalHouse),event.detail===0,button);return;}
    if(a.cityPreset!==undefined&&a.cityKind==='birth'){
      chooseCityPreset(a.cityKind,a.cityPreset);return;
    }
    if(a.cityChoice!==undefined&&a.cityKind==='birth'){
      const state=cityState(a.cityKind);
      if(state.open)chooseCity(a.cityKind,state.options[Number(a.cityChoice)]);
      return;
    }
    if(a.personalNew){
      calendarSheet=false;personalEditor='new';render();
      $('personalTitle')?.focus({preventScroll:true});return;
    }
    if(a.personalEdit){
      if(!state.calendarEvents.some(e=>e.id===a.personalEdit))return;
      calendarSheet=false;personalEditor=a.personalEdit;render();
      $('personalTitle')?.focus({preventScroll:true});return;
    }
    if(a.personalClose){personalEditor=null;pendingDayFocus=selected;render();return;}
    if(a.personalDelete){
      const item=state.calendarEvents.find(e=>e.id===a.personalDelete);
      if(!item||!confirm('Supprimer « '+item.title+' » ?'))return;
      state.calendarEvents=state.calendarEvents.filter(e=>e.id!==item.id);
      personalDrafts.delete(personalDraftKey());persist('Événement supprimé');personalEditor=null;render();return;
    }
    if(a.calendarSheetClose){calendarSheet=false;calendarInterval=null;pendingDayFocus=selected;render();return;}
    if(a.journalReturn){returnFromJournal();return;}
    if(a.goto){go(a.goto);return;}
    if(a.calendarOpenDay){
      calendarSheet=false;personalEditor=null;
      rememberRouteScroll();activeTab='today';openDetail=null;todayExpanded=false;pendingPageFocus=true;
      requestRouteScroll();render();writeBrowserRoute('push');
      return;
    }
    if(a.mode){state.mode=a.mode;calendarInterval=null;openDetail=null;persist();refresh();updateGlobalSettings('[data-mode="'+a.mode+'"]');return;}
    if(a.month){
      month=new Date(month.getFullYear(),month.getMonth()+Number(a.month),1);
      selected=isoDay(month);calendarInterval=null;calendarSheet=false;
      personalEditor=null;openDetail=null;refresh();writeBrowserRoute('replace');return;
    }
    if(a.day){
      calendarInterval=null;
      calendarSheet=activeTab==='calendar';personalEditor=null;
      pendingDayFocus=calendarSheet?null:a.day;
      selectDay(a.day);return;
    }
    if(a.offset){const [year,mon,day]=selected.split('-').map(Number);selectDay(isoDay(new Date(year,mon-1,day+Number(a.offset))));return;}
    if(a.event!==undefined){
      calendarSheet=false;personalEditor=null;
      openDetail=renderedEvents[Number(a.event)]||null;render();
      $('detailPanel')?.focus({preventScroll:true});
      $('detailPanel')?.scrollIntoView({
        behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth',
        block:'start'
      });
      return;
    }
    if(a.close){const closing=openDetail;openDetail=null;render();const index=renderedEvents.indexOf(closing);if(index>=0)$('app').querySelector('[data-event="'+index+'"]')?.focus({preventScroll:true});return;}
    if(a.prompt){initDraft();journalDraft.note=[journalDraft.note,a.prompt+'\n'].filter(Boolean).join('\n').trimStart().slice(0,10000);persistJournalDraft();go('journal');return;}
    if(a.mood){captureDraft();journalDraft.mood=Number(a.mood);persistJournalDraft();render();return;}
    if(a.tag){captureDraft();const index=journalDraft.tags.indexOf(a.tag);if(index<0)journalDraft.tags.push(a.tag);else journalDraft.tags.splice(index,1);persistJournalDraft();render();return;}
    if(a.save){captureDraft();state.journal[selected]={mood:journalDraft.mood,energy:journalDraft.energy,tags:[...journalDraft.tags],note:journalDraft.note.trim(),updatedAt:new Date().toISOString()};delete state.journalDrafts[selected];journalDraft=null;persist('Journal enregistré');render();return;}
    if(a['deleteNote'] && confirm('Supprimer cette journée du journal ?')){delete state.journal[selected];delete state.journalDrafts[selected];persist('Note supprimée');journalDraft=null;render();return;}
    if(a.export){const blob=new Blob([localState.exportBackup(state)],{type:'application/json'});const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download='ASTRA-sauvegarde.json';link.click();setTimeout(()=>URL.revokeObjectURL(url),1500);return;}
    if(a.import){$('importFile')?.click();return;}
    if(a.clear&&confirm('Effacer le thème natal, les notes locales et les brouillons ?')){
      if(!await replacePersistedState(null,true))return;
      refresh();updateGlobalSettings('[data-clear]');show('Données supprimées');
    }
  });
  $('app').addEventListener('cancel',event=>{
    if(event.target.id==='personalEventDialog'){
      event.preventDefault();personalEditor=null;pendingDayFocus=selected;render();return;
    }
    if(event.target.id==='calendarDayDialog'){
      event.preventDefault();calendarSheet=false;calendarInterval=null;pendingDayFocus=selected;render();return;
    }
  },true);
  $('app').addEventListener('keydown',event=>{
    const kind=event.target.id==='birthCity'?'birth':null;
    if(kind){
      const state=cityState(kind),value=cityText(kind).trim();
      const confirmed=citySelected(kind)?.label===cityText(kind);
      if(event.key==='ArrowDown'||event.key==='ArrowUp'){
        event.preventDefault();
        if(!state.open){state.open=true;
          if(value.length>=3&&!confirmed&&!state.options.length&&!state.loading)queueCityLookup(kind);
        }
        moveCityActive(kind,event.key==='ArrowDown'?1:-1);return;
      }
      if(event.key==='Escape'&&state.open){
        event.preventDefault();state.open=false;state.active=-1;renderCityMenu(kind);return;
      }
      if(event.key==='Enter'&&state.open){
        const count=value&&!confirmed?state.options.length:cityPresets.length;
        if(count){
          event.preventDefault();
          const index=state.active>=0?state.active:0;
          if(!value||confirmed)chooseCityPreset(kind,cityPresets[index]);
          else chooseCity(kind,state.options[index]);
          return;
        }
      }
    }
    if(event.key==='Escape'&&personalEditor!==null){
      event.preventDefault();personalEditor=null;pendingDayFocus=selected;render();return;
    }
    if(event.key==='Escape'&&calendarSheet){
      event.preventDefault();calendarSheet=false;calendarInterval=null;pendingDayFocus=selected;render();return;
    }
    if(event.key==='Escape'&&natalSelection){
      event.preventDefault();
      $('app').querySelector('[data-close-natal-detail]')?.click();
      return;
    }
    if(!['Enter',' '].includes(event.key))return;
    const item=event.target.closest('[role="button"][data-natal-body], [role="button"][data-natal-house], [role="button"][data-transit-body]');
    if(!item)return;
    event.preventDefault();
    if(item.dataset.transitBody)natalChoose('transit',item.dataset.transitBody,true,item);
    else if(item.dataset.natalBody)natalChoose('planet',item.dataset.natalBody,true,item);
    else natalChoose('house',Number(item.dataset.natalHouse),true,item);
  });
  $('app').addEventListener('input',event=>{
    if(event.target.closest('#personalEventForm'))capturePersonalDraft();
    if(event.target.id==='journalSearch'){updateJournalSearch(event.target.value);return;}
    if(event.target.id==='journalNote'){captureDraft();persistJournalDraft();return;}
    if(event.target.id==='personalAllDay'){
      const fields=$('personalTimeFields');
      if(fields)fields.hidden=event.target.checked;
      return;
    }
    if(event.target.id==='energyRange'){initDraft();journalDraft.energy=Number(event.target.value);persistJournalDraft();$('energyValue').textContent=journalDraft.energy+'/5';}
    if(event.target.id==='birthCity'){
      clearValidationError('birthCity');
      const d=draft();d.city=event.target.value;
      if(placeSearch.selected&&d.city!==placeSearch.selected.label){
        placeSearch.selected=null;placeSearch.needFold=false;d.fold=null;
        const notice=$('app').querySelector('.astra-birth-settings .city-confirmed');
        if(notice){notice.className='city-unselected';notice.textContent='Ville modifiée : sélectionne une suggestion.';}
      }
      queueCityLookup('birth');return;
    }
    if(event.target.id==='birthDate'||event.target.id==='birthTime'){
      clearValidationError(event.target.id);
      const d=draft();d[event.target.id==='birthDate'?'date':'time']=event.target.value;
      d.fold=null;placeSearch.needFold=false;
      if(placeSearch.selected){const v=document.querySelector('.city-confirmed p');if(v)v.textContent=offsetDescription(d,placeSearch.selected);}
    }

  });
  // Opening a blank picker immediately shows common cities. No keypress or
  // submit button is required. Closing never destroys the current form input.
  $('app').addEventListener('click',event=>{
    const kind=event.target.id==='birthCity'?'birth':null;
    if(!kind)return;
    const state=cityState(kind);
    if(citySelected(kind)?.label===cityText(kind)){
      state.open=true;state.active=-1;renderCityMenu(kind);
    }
  });
  $('app').addEventListener('focusin',event=>{
    const kind=event.target.id==='birthCity'?'birth':null;
    if(!kind)return;
    const state=cityState(kind);
    if(citySelected(kind)?.label===cityText(kind))return;
    state.open=true;
    if(cityText(kind).trim().length>=3&&!state.options.length&&!state.loading)
      queueCityLookup(kind);
    else renderCityMenu(kind);
  });
  $('app').addEventListener('focusout',event=>{
    const kind=event.target.id==='birthCity'?'birth':null;
    if(!kind)return;
    setTimeout(()=>{
      const picker=$(cityInputId(kind))?.closest('[data-city-picker]');
      if(picker&&!picker.contains(document.activeElement)){
        const state=cityState(kind);state.open=false;state.active=-1;
        renderCityMenu(kind);
      }
    },120);
  });
  document.addEventListener('change',async event=>{
    if(event.target.closest('#personalEventForm'))capturePersonalDraft();
    if(event.target.id==='astraCalendarDatePicker'){
      const day=event.target.value;
      if(!validRouteDay(day))return;
      calendarInterval=null;calendarSheet=true;personalEditor=null;pendingDayFocus=null;
      selectDay(day);return;
    }
    if(event.target.id==='transitDay'||event.target.id==='transitTime'){
      captureBirthForm();
      const date=$('transitDay')?.value||state.transitDay;
      const time=$('transitTime')?.value||state.transitTime;
      if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!/^([01]\d|2[0-3]):[0-5]\d$/.test(time))return;
      const changedId=event.target.id;
      state.transitDay=date;state.transitTime=time;natalSelection=null;persist();render();
      $(changedId)?.focus({preventScroll:true});return;
    }
    if(event.target.id==='unknownBirthTime'){clearValidationError('birthTime');clearValidationError('fold');captureBirthForm();birthDraft.timeKnown=!event.target.checked;birthDraft.fold=null;placeSearch.needFold=false;render();return;}
    if(event.target.id==='fold'){clearValidationError('fold');captureBirthForm();return;}
    if(event.target.id==='eventFilter'){state.filter=event.target.value;persist();openDetail=null;render();return;}
    if(event.target.id==='journalSearch'){updateJournalSearch(event.target.value);return;}
    if(event.target.id==='importFile'&&event.target.files?.[0]){
      try {
        const file=event.target.files[0];if(file.size>2000000)throw Error('Sauvegarde trop volumineuse');
        const backup = localState.importBackup(await file.text());
        if(!confirm('Remplacer les données locales et les brouillons par la sauvegarde ?'))return;
        if(!await replacePersistedState(backup))return;
        refresh();updateGlobalSettings('[data-import]');show('Sauvegarde importée');
      } catch(err){show('Import impossible : '+(err?.message||'Erreur'));}
    }
  });
  $('app').addEventListener('submit',event=>{
    if(event.target.id==='personalEventForm'){
      event.preventDefault();
      const form=event.target;
      const input=id=>form.querySelector('#'+id);
      const title=input('personalTitle').value.trim();
      const start=input('personalStart').value,end=input('personalEnd').value;
      const allDay=input('personalAllDay').checked;
      const startTime=input('personalStartTime').value,endTime=input('personalEndTime').value;
      const color=input('personalColor').value,note=input('personalNote').value;
      const error=$('personalEventError');
      const invalid=message=>{if(error){error.textContent=message;error.hidden=false;}};
      if(!title||title.length>120){invalid('Indique un titre de 120 caractères au maximum.');return;}
      if(!validRouteDay(start)||!validRouteDay(end)){invalid('Indique des dates valides.');return;}
      if(end<start){invalid('Le dernier jour doit être postérieur ou égal au premier.');return;}
      if(!allDay&&(!/^([01]\d|2[0-3]):[0-5]\d$/.test(startTime)||
        !/^([01]\d|2[0-3]):[0-5]\d$/.test(endTime)||
        (start===end&&endTime<=startTime))){
        invalid('Vérifie les horaires : la fin doit suivre le début.');return;
      }
      if(!calendarColors.includes(color)){invalid('Couleur non reconnue.');return;}
      const existing=personalEditor!=='new'?
        state.calendarEvents.find(item=>item.id===personalEditor):null;
      if(personalEditor!=='new'&&!existing){invalid('Événement introuvable.');return;}
      if(!existing&&state.calendarEvents.length>=2000){invalid('Limite de 2 000 événements atteinte.');return;}
      const id=existing?.id||window.crypto?.randomUUID?.().replaceAll('-','')||
        'e'+Date.now().toString(36)+Math.random().toString(36).slice(2,12);
      const entry={id,title,start,end,allDay,startTime:allDay?'':startTime,
        endTime:allDay?'':endTime,color,note:note.slice(0,3000)};
      if(existing)state.calendarEvents=state.calendarEvents.map(item=>item.id===id?entry:item);
      else state.calendarEvents.push(entry);
      personalDrafts.delete(personalDraftKey());persist(existing?'Événement modifié':'Événement créé');personalEditor=null;calendarSheet=false;
      const [y,m]=start.split('-').map(Number);
      selected=start;
      if(month.getFullYear()!==y||month.getMonth()!==m-1){
        month=new Date(y,m-1,1);refresh();
      }else render();
      writeBrowserRoute('replace');
      return;
    }
    if(event.target.id!=='birthForm')return;
    event.preventDefault();
    captureBirthForm();
    const d=draft(),place=placeSearch.selected;
    try {
      if(!/^\d{4}-\d{2}-\d{2}$/.test(d.date)){
        showValidationError('birth','birthDate','Indique une date de naissance valide.');return;
      }
      if(d.timeKnown&&!/^\d{2}:\d{2}$/.test(d.time)){
        showValidationError('birth','birthTime','Indique une heure de naissance valide.');return;
      }
      if(!place)throw Error('Recherche et sélection de la ville de naissance obligatoires');
      if(d.city!==place.label)throw Error('Sélectionne la ville dans les résultats de recherche');
      if(!E)throw Error('Moteur non chargé');
      const profile={date:d.date,time:d.timeKnown?d.time:null,timeKnown:d.timeKnown!==false,timezone:place.timezone,latitude:place.latitude,
        longitude:place.longitude,place:{...place},fold:d.timeKnown?d.fold:null};
      try{E.validateProfile(profile);}catch(err){
        if(d.timeKnown!==false && /ambiguë/.test(err?.message||'') && d.fold===null){
          placeSearch.needFold=true;showValidationError('birth','fold','Cette heure a eu lieu deux fois : choisis la première ou la deuxième occurrence.');return;
        }
        throw err;
      }
      state.profile=profile;state.orb='auto';cache.clear();natalCache.clear();pendingMonthKey=null;persist('Thème natal enregistré');birthDraft=null;birthValidation=null;placeSearch.needFold=false;
      profileScreen='overview';refresh();
    } catch(err){
      const message=err?.message||'Impossible de calculer le thème natal.';
      const field=/date|période natale/i.test(message)?'birthDate':
        /heure|occurrence/i.test(message)?'birthTime':'birthCity';
      showValidationError('birth',field,message);
    }
  });
  function restoreBrowserRoute(){
    if(!webRouting||window.location.hash===currentBrowserHash())return;
    const route=readBrowserRoute();
    if(route)applyBrowserRoute(route);
    else{
      applyBrowserRoute({tab:'today',day:null});
      writeBrowserRoute('replace');
    }
  }
  window.addEventListener('popstate',restoreBrowserRoute);
  window.addEventListener('hashchange',restoreBrowserRoute);
  const initialBrowserRoute=readBrowserRoute();
  if(initialBrowserRoute)applyBrowserRoute(initialBrowserRoute,{focus:false});
  else{
    refresh();
    writeBrowserRoute('replace');
  }
})();
