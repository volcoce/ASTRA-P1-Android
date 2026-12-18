'use strict';

// Classic script shared by the Android WebView and the browser preview.
// Resolve localStorage only inside operations: even reading it can throw.
const createAstraLocalState = ({today, validateProfile, validRouteDay, themes, filtersMap}) => {
  const format = 'astra-public-v1';
  const migrationMarker = 'astra-native-storage-v1';
  let native = null, opening = false, revision = null, pending = 0, failure = null;
  let tail = Promise.resolve();
  const defaultState = () => ({
    profile:null, mode:'tropical', natalView:'essential', showNatalDegrees:false,
    natalZodiac:'tropical', natalAspectFilter:'all', houseSystem:'placidus',
    wheelLayout:'natal', natalZoom:1, transitDay:today(), transitTime:'12:00',
    orb:'auto', filter:'all', appearance:'system', elementPalette:'vivid',
    journal:{}, journalDrafts:{}, calendarEvents:[]
  });

  function sanitizeJournal(raw) {
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return {};
    const journal = Object.create(null);
    for (const [date, entry] of Object.entries(raw).slice(0, 5000)) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(date) || !entry || typeof entry !== 'object' || Array.isArray(entry)) continue;
      const mood = Number(entry.mood);
      if (!Number.isInteger(mood) || mood < 1 || mood > 5) continue;
      const energy = entry.energy == null ? null : Number(entry.energy);
      journal[date] = {
        mood,
        energy: Number.isInteger(energy) && energy >= 1 && energy <= 5 ? energy : null,
        tags: Array.isArray(entry.tags) ? [...new Set(entry.tags.filter(t => Object.hasOwn(themes, t)))].slice(0, 6) : [],
        note: String(entry.note || '').slice(0, 10000),
        updatedAt: typeof entry.updatedAt === 'string' ? entry.updatedAt : ''
      };
    }
    return journal;
  }
  // Personal events share the existing local backup. End dates are inclusive.
  const calendarColors=['blue','purple','green','orange','rose','slate'];
  function sanitizeCalendarEvents(raw){
    if(!Array.isArray(raw))return [];
    const seen=new Set(),items=[];
    for(const value of raw.slice(0,2000)){
      if(!value||typeof value!=='object'||Array.isArray(value))continue;
      const id=String(value.id||'');
      if(!/^[a-zA-Z0-9_-]{1,90}$/.test(id)||seen.has(id))continue;
      const title=String(value.title||'').trim().slice(0,120);
      const start=String(value.start||''),end=String(value.end||'');
      if(!title||!validRouteDay(start)||!validRouteDay(end)||end<start)continue;
      const allDay=value.allDay!==false;
      const startTime=typeof value.startTime==='string'?value.startTime:'09:00';
      const endTime=typeof value.endTime==='string'?value.endTime:'10:00';
      if(!allDay&&(!/^([01]\d|2[0-3]):[0-5]\d$/.test(startTime)||
        !/^([01]\d|2[0-3]):[0-5]\d$/.test(endTime)||
        (start===end&&endTime<=startTime)))continue;
      seen.add(id);
      items.push({id,title,start,end,allDay,
        startTime:allDay?'':startTime,endTime:allDay?'':endTime,
        color:calendarColors.includes(value.color)?value.color:'blue',
        note:String(value.note||'').slice(0,3000)});
    }
    return items;
  }

  function cleanState(raw, {strictProfile = false} = {}) {
    const base = defaultState();
    if (!raw || typeof raw !== 'object') return base;
    let profile = null;
    if (raw.profile) {
      try {
        validateProfile(raw.profile);
        profile = raw.profile;
      } catch (error) {
        if (strictProfile) throw error;
        // Keep valid notes and settings even if an old profile is invalid.
      }
    }
    const choice = (key, options) => options.includes(raw[key]) ? raw[key] : base[key];
    return {
      profile,
      mode:choice('mode', ['tropical','sidereal']),
      showNatalDegrees:raw.showNatalDegrees===true,
      natalView:choice('natalView', ['essential','complete']),
      natalZodiac:choice('natalZodiac', ['tropical','sidereal']),
      natalAspectFilter:choice('natalAspectFilter', ['all','Conjonction','Sextile','Carré','Trigone','Opposition']),
      houseSystem:choice('houseSystem', ['placidus','equal','whole']),
      wheelLayout:choice('wheelLayout', ['natal','double']),
      natalZoom:choice('natalZoom', [1,1.25,1.5,1.75,2]),
      transitDay:typeof raw.transitDay==='string' && /^\d{4}-\d{2}-\d{2}$/.test(raw.transitDay)
        ? raw.transitDay : base.transitDay,
      transitTime:typeof raw.transitTime==='string' && /^([01]\d|2[0-3]):[0-5]\d$/.test(raw.transitTime)
        ? raw.transitTime : base.transitTime,
      orb:base.orb,
      filter:Object.hasOwn(filtersMap,raw.filter) ? raw.filter : base.filter,
      appearance:['system','light','dark'].includes(raw.appearance) ? raw.appearance : base.appearance,
      elementPalette:choice('elementPalette', ['classic','vivid']),
      journal:sanitizeJournal(raw.journal),
      journalDrafts:sanitizeJournal(raw.journalDrafts),
      calendarEvents:sanitizeCalendarEvents(raw.calendarEvents)
    };
  }

  function load() {
    if(native || opening || failure) throw Error('Native storage owns the state');
    let marker;
    try { marker=localStorage.getItem(migrationMarker); } catch { return defaultState(); }
    if(marker!=null) throw Error('Native storage required');
    try {
      return cleanState(JSON.parse(localStorage.getItem(format) || '{}'));
    } catch {
      return defaultState();
    }
  }

  function importBackup(text) {
    const backup = JSON.parse(text);
    if (backup.format !== format) throw Error('Format non reconnu');
    return cleanState(backup, {strictProfile:true});
  }

  function exportBackup(state) {
    return JSON.stringify({format, exportedAt:new Date().toISOString(), ...state}, null, 2);
  }

  // Missing legacy fields may acquire defaults, but populated values and
  // unknown fields must never disappear through automatic normalization.
  function preserved(before, after) {
    if(before===null || typeof before!=='object')return Object.is(before,after);
    if(!after || typeof after!=='object'||Array.isArray(before)!==Array.isArray(after))return false;
    if(Array.isArray(before)&&before.length!==after.length)return false;
    return Object.keys(before).every(key=>Object.hasOwn(after,key)&&preserved(before[key],after[key]));
  }
  function checkedSnapshot(raw) {
    const value=JSON.parse(raw);
    if(!value||typeof value!=='object'||Array.isArray(value))throw Error('Invalid v1 state');
    const clean=cleanState(value,{strictProfile:true});
    if(!preserved(value,clean))throw Error('Legacy state requires explicit recovery');
    return clean;
  }
  async function openEncrypted(client) {
    if(native||opening||failure)throw Error('Native storage already selected');
    opening=true;
    try {
      const legacy=localStorage.getItem(format)??null;
      const marker=localStorage.getItem(migrationMarker)??null;
      if(legacy!==null)checkedSnapshot(legacy);
      const raw=legacy??JSON.stringify(defaultState());
      // Native open authenticates the existing state and its original migration
      // fingerprint, or atomically creates the first encrypted envelope.
      const stored=await client.open(legacy!==null,marker!==null,raw);
      if(stored.raw===null||stored.revision===null||!['pending','ready'].includes(stored.status))
        throw Error('Migration read-back failed');
      const state=checkedSnapshot(stored.raw);
      if(legacy!==null&&stored.status!=='pending')throw Error('Legacy cleanup was not authorized');
      if((localStorage.getItem(format)??null)!==legacy)throw Error('Legacy state changed');
      // Keep the WebView marker as a downgrade warning only. It is not proof of
      // durable ownership; the encrypted native record is authoritative.
      localStorage.setItem(migrationMarker,'1');
      if(localStorage.getItem(migrationMarker)!=='1')throw Error('Ownership marker unavailable');
      if(legacy!==null){
        localStorage.removeItem(format);
        if(localStorage.getItem(format)!=null)throw Error('Legacy cleanup incomplete');
      }
      // A synchronous getItem read-back is not disk persistence. The native
      // record stays pending until another app process sees absence.
      if(stored.status==='pending'){
        const error=Error('Migration cleanup awaiting process restart');
        error.code='migration-pending';
        throw error;
      }
      revision=stored.revision;
      native=client;
      return state;
    } catch(error) {
      failure=error;
      client.close();
      throw error;
    } finally { opening=false; }
  }

  function save(state) {
    if(failure||opening)throw Error('Storage recovery required');
    const raw=JSON.stringify(state);
    if(!native){localStorage.setItem(format,raw);return;}
    // Bounded FIFO: immutable bytes, durable acknowledgement, stop on failure.
    if(pending>=32){
      failure=Error('Storage queue full; recovery required');
      return Promise.reject(failure);
    }
    pending++;
    const job=tail.then(async()=>{
      if(failure)throw failure;
      checkedSnapshot(raw);
      const result=await native.replace(revision,raw);
      revision=result.revision;
    }).catch(error=>{failure=error;throw error;}).finally(()=>{pending--;});
    tail=job.catch(()=>{});
    return job;
  }

  function clear() {
    if(failure||opening)throw Error('Storage recovery required');
    const next=defaultState();
    if(native)return save(next).then(()=>next);
    localStorage.removeItem(format);
    return next;
  }

  return {calendarColors, load, save, clear, importBackup, exportBackup, openEncrypted,
    hasPending:()=>pending>0, encrypted:()=>native!==null};
};


// Native transport only. Do not select it as the live writer before migration acceptance.
const createAstraNativeStorageClient = (port, {timeoutMs=15000}={}) => {
  if (!port || typeof port.postMessage !== 'function') throw Error('Native storage unavailable');
  const maxBytes=16*1024*1024;
  const revisionPattern=/^[0-9a-f]{64}$/;
  let pending=null, failed=false;
  const finish=(error,result,uncertain=false)=>{
    if(!pending)return;
    const {resolve,reject,timer}=pending;
    pending=null;
    clearTimeout(timer);
    if(uncertain)failed=true;
    if(error)reject(Error(error));else resolve(result);
  };
  port.onmessage=event=>{
    if(!pending||typeof event.data!=='string')return;
    if(!event.data.startsWith('v2|'+pending.id+'|'))return; // Old/foreign reply.
    const match=/^v2\|[0-9a-f]{32}\|(opened|saved|error)\|([^|]*)\|([\s\S]*)$/.exec(event.data);
    if(!match||event.data.length>maxBytes+128){finish('Native storage response invalid',null,true);return;}
    const [,kind,revision,payload]=match;
    if(kind==='error'){
      if(!['busy','size','invalid','conflict','not-ready','storage-failed'].includes(revision)||payload!==''){
        finish('Native storage response invalid',null,true);return;
      }
      finish('Native storage '+revision,null,revision==='storage-failed');return;
    }
    if(!revisionPattern.test(revision)){finish('Native storage revision invalid',null,true);return;}
    if(pending.op==='open'&&kind==='opened'){
      try{
        const split=payload.indexOf('|');
        const status=payload.slice(0,split),raw=payload.slice(split+1);
        const value=JSON.parse(raw);
        if(split<0||!['pending','ready'].includes(status)||!value||typeof value!=='object'||Array.isArray(value)||
            new TextEncoder().encode(raw).length>maxBytes)throw Error();
        finish(null,{revision,raw,status});
      }catch{finish('Native storage snapshot invalid',null,true);}
      return;
    }
    if(pending.op==='replace'&&kind==='saved'&&payload===''){
      finish(null,{revision});return;
    }
    finish('Native storage response invalid',null,true);
  };
  function request(op, suffix=''){
    if(failed)return Promise.reject(Error('Native storage recovery or reload required'));
    if(pending)return Promise.reject(Error('Native storage busy'));
    return new Promise((resolve,reject)=>{
      const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('');
      const timer=setTimeout(()=>finish('Native storage outcome unknown',null,true),timeoutMs);
      pending={id,op,resolve,reject,timer};
      try{port.postMessage('v2|'+id+'|'+op+suffix);}
      catch{finish('Native storage outcome unknown',null,true);}
    });
  }
  function validateRaw(raw){
    try{
      const value=JSON.parse(raw);
      return typeof raw==='string'&&value&&typeof value==='object'&&!Array.isArray(value)&&
        new TextEncoder().encode(raw).length<=maxBytes;
    }catch{return false;}
  }
  return {
    open:(hasLegacy,hasMarker,raw)=>{
      if(typeof hasLegacy!=='boolean'||typeof hasMarker!=='boolean'||!validateRaw(raw))
        return Promise.reject(Error('Invalid native storage snapshot'));
      return request('open','|'+(hasLegacy?'L':'N')+(hasMarker?'1':'0')+'|'+raw);
    },
    replace:(expected,raw)=>{
      if(typeof expected!=='string'||!revisionPattern.test(expected))
        return Promise.reject(Error('Invalid native storage revision'));
      if(!validateRaw(raw))return Promise.reject(Error('Invalid native storage snapshot'));
      return request('replace','|'+expected+'|'+raw);
    },
    close:()=>{
      failed=true;
      port.onmessage=null;
      finish('Native storage closed',null,true);
    }
  };
};
