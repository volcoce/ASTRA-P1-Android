'use strict';

// Classic script shared by the Android WebView and the browser preview.
// Resolve localStorage only inside operations: even reading it can throw.
const createAstraLocalState = ({today, validateProfile, validRouteDay, themes, filtersMap}) => {
  const format = 'astra-public-v1';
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

  function save(state) {
    localStorage.setItem(format, JSON.stringify(state));
  }

  function clear() {
    localStorage.removeItem(format);
    return defaultState();
  }

  return {calendarColors, load, save, clear, importBackup, exportBackup};
};
