import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const assets = new URL('../app/src/main/assets/', import.meta.url);
const script = readFileSync(new URL('local-state.js', assets), 'utf8');
const format = 'astra-public-v1';
const day = '2026-11-24';
const note = {mood:3, energy:4, tags:['repos'], note:'Fixture', updatedAt:''};
const profile = {date:'2000-01-02', timeKnown:false};
const backup = fields => JSON.stringify({format, ...fields});

function fixture(initial) {
  const values = new Map([[format, initial], ['other', 'keep']]);
  const localStorage = {
    getItem:key => values.get(key),
    setItem:(key, value) => values.set(key, value),
    removeItem:key => values.delete(key)
  };
  const create = vm.runInNewContext(script + '\ncreateAstraLocalState', {localStorage});
  const store = create({
    today:() => day,
    validateProfile:p => { if (!p.date) throw Error('Invalid profile'); },
    validRouteDay:value => value === day,
    themes:{repos:'Repos'},
    filtersMap:{all:'Tous', slow:'Transits lents'}
  });
  return {store, values, localStorage};
}

test('the browser loads the local state module before the app', () => {
  const html = readFileSync(new URL('index.html', assets), 'utf8');
  assert.match(html, /<script src="local-state\.js" defer><\/script>[\s\S]*?<script src="app\.js" defer>/);
});

test('v1 round trip preserves unknown birth time, preferences, events and unsaved drafts', () => {
  const {store, values} = fixture(backup({
    profile, appearance:'dark', filter:'slow', showNatalDegrees:true, elementPalette:'classic',
    journal:{[day]:note}, journalDrafts:{[day]:{...note, note:'Draft'}},
    calendarEvents:[{id:'one', start:day, end:day, title:'Event', allDay:true}]
  }));
  const state = store.load();
  assert.equal(state.profile.timeKnown, false);
  assert.equal(state.showNatalDegrees, true);
  assert.equal(state.appearance, 'dark');
  assert.equal(state.elementPalette, 'classic');
  assert.equal(state.filter, 'slow');
  assert.equal(state.journal[day].note, 'Fixture');
  assert.equal(state.journalDrafts[day].note, 'Draft');
  assert.equal(state.calendarEvents[0].title, 'Event');
  const text = store.exportBackup(state);
  assert.equal(JSON.parse(text).format, format);
  assert.ok(Number.isFinite(Date.parse(JSON.parse(text).exportedAt)));
  assert.deepEqual(store.importBackup(text), state);
  store.save(state);
  assert.equal(values.get(format), JSON.stringify(state));
  assert.deepEqual(store.load(), state);
  assert.equal(store.clear().profile, null);
  assert.equal(values.has(format), false);
  assert.equal(values.get('other'), 'keep');
  assert.equal(store.load().journal[day], undefined);
});

test('local recovery keeps notes but explicit import rejects invalid profiles without writing', () => {
  const bad = backup({profile:{}, journal:{[day]:note}});
  const {store, values} = fixture(bad);
  assert.equal(store.load().profile, null);
  assert.equal(store.load().journal[day].note, 'Fixture');
  assert.throws(() => store.importBackup(bad), /Invalid profile/);
  assert.throws(() => store.importBackup('{}'), /Format non reconnu/);
  assert.throws(() => store.importBackup('{'), {name:'SyntaxError'});
  assert.equal(values.get(format), bad);
});

test('invalid preferences, note fields and duplicate tags are normalized for notes and drafts', () => {
  const {store} = fixture();
  const entries = {
    [day]:{mood:'4', energy:7, tags:['repos','repos','constructor'], note:'x'.repeat(10001)},
    '2026-11-25':{mood:0}, invalid:note
  };
  const state = store.importBackup(backup({
    appearance:'unknown', elementPalette:'unknown', natalZoom:4, showNatalDegrees:'true',
    filter:'constructor', journal:entries, journalDrafts:entries
  }));
  assert.equal(state.appearance, 'system');
  assert.equal(state.elementPalette, 'vivid');
  assert.equal(state.natalZoom, 1);
  assert.equal(state.showNatalDegrees, false);
  assert.equal(state.filter, 'all');
  for (const journal of [state.journal, state.journalDrafts]) {
    assert.deepEqual(Object.keys(journal), [day]);
    assert.equal(journal[day].energy, null);
    assert.deepEqual([...journal[day].tags], ['repos']);
    assert.equal(journal[day].note.length, 10000);
  }
});

test('malformed or unreadable local data yields fresh defaults without overwriting storage', () => {
  const {store, values, localStorage} = fixture('{');
  const first = store.load();
  first.journal[day] = note;
  localStorage.getItem = () => { throw Error('Storage disabled'); };
  const second = store.load();
  assert.equal(second.transitDay, day);
  assert.equal(second.journal[day], undefined);
  assert.equal(values.get(format), '{');
  localStorage.setItem = () => { throw Error('Quota'); };
  assert.throws(() => store.save(first), /Quota/);
});

test('legacy drafts without a timestamp normalize once and survive another round trip', () => {
  const draft = {mood:3, energy:3, tags:[], note:'Unpublished'};
  const legacy = backup({journalDrafts:{[day]:draft}});
  const {store} = fixture(legacy);
  const loaded = store.load();
  assert.deepEqual(JSON.parse(JSON.stringify(loaded.journalDrafts[day])), {...draft, updatedAt:''});
  assert.deepEqual(store.importBackup(legacy), loaded);
  assert.equal(JSON.stringify(store.importBackup(store.exportBackup(loaded))), JSON.stringify(loaded));
});


function nativeFixture(timeoutMs=1000){
  let counter=0;
  const port={sent:[],onmessage:null,postMessage(message){this.sent.push(message);}};
  const create=vm.runInNewContext(script+'\ncreateAstraNativeStorageClient',{
    TextEncoder,Uint8Array,setTimeout,clearTimeout,crypto:{getRandomValues:a=>{a.fill(++counter);return a;}}
  });
  const client=create(port,{timeoutMs});
  const reply=(kind,revision,payload='',index=port.sent.length-1,version='v2')=>{
    const id=port.sent[index].split('|')[1];
    port.onmessage({data:version+'|'+id+'|'+kind+'|'+revision+'|'+payload});
  };
  return {port,client,reply};
}

const rev='a'.repeat(64);
test('native transport preserves exact raw snapshots, phase and revision acknowledgements',async()=>{
  const {client,port,reply}=nativeFixture();
  const raw='{"note":"étoile|fixture"}';
  const opening=client.open(true,false,raw);
  assert.ok(port.sent[0].endsWith('|open|L0|'+raw));
  reply('opened',rev,'pending|'+raw);
  const loaded=await opening;
  assert.equal(loaded.raw,raw);
  assert.equal(loaded.status,'pending');
  assert.equal(loaded.revision,rev);
  const save=client.replace(rev,raw);
  assert.ok(port.sent[1].endsWith('|replace|'+rev+'|'+raw));
  reply('saved','b'.repeat(64));
  assert.equal((await save).revision,'b'.repeat(64));
  client.close();
});

test('native client rejects concurrent writes and ignores stale/wrong-version replies',async()=>{
  const {client,reply}=nativeFixture();
  const first=client.open(false,false,'{}');
  await assert.rejects(client.replace(rev,'{}'),/busy/);
  reply('opened',rev,'ready|{}');
  await first;
  const second=client.replace(rev,'{}');
  reply('opened',rev,'ready|{}',0);
  reply('saved','b'.repeat(64),'',1,'v1');
  reply('saved','b'.repeat(64));
  assert.equal((await second).revision,'b'.repeat(64));
  client.close();
});

test('native failure and timeout never turn into defaults or retry writes',async()=>{
  const {client,port,reply}=nativeFixture();
  const first=client.open(false,false,'{}');
  reply('error','storage-failed');
  await assert.rejects(first,/storage-failed/);
  await assert.rejects(client.replace(rev,'{}'),/recovery/);
  assert.equal(port.sent.length,1);
  client.close();
  const timed=nativeFixture(5);
  await assert.rejects(timed.client.replace(rev,'{}'),/outcome unknown/);
  await assert.rejects(timed.client.open(false,false,'{}'),/recovery/);
  assert.equal(timed.port.sent.length,1);
  timed.client.close();
});

test('native conflict, malformed reply and invalid payload cannot be treated as saved',async()=>{
  const {client,port,reply}=nativeFixture();
  await assert.rejects(client.replace('bad','{}'),/revision/);
  await assert.rejects(client.open(false,false,'[]'),/snapshot/);
  assert.equal(port.sent.length,0);
  const save=client.replace(rev,'{}');
  reply('error','conflict');
  await assert.rejects(save,/conflict/);
  const load=client.open(false,false,'{}');
  reply('opened',rev,'ready|not JSON');
  await assert.rejects(load,/snapshot invalid/);
  await assert.rejects(client.open(false,false,'{}'),/recovery/);
  client.close();
});

test('native transport rejects unknown ownership phase',async()=>{
  const {client,reply}=nativeFixture();
  const opening=client.open(false,false,'{}');
  reply('opened',rev,'unknown|{}');
  await assert.rejects(opening,/snapshot invalid/);
});

function migrationFixture(initial, ledger={raw:null,original:null,epoch:null,revision:null,count:0}, process='p1'){
  const legacy=fixture(initial);
  if(initial==null)legacy.values.delete(format);
  const calls=[];
  const bump=()=>ledger.revision=(++ledger.count).toString(16).padStart(64,'0');
  const client={
    async open(hasLegacy,hasMarker,next){
      calls.push('open');
      if(ledger.raw===null){
        if(hasMarker)throw Error('Previously owned vault missing');
        ledger.raw=next;ledger.original=hasLegacy?next:null;ledger.epoch=hasLegacy?process:null;bump();
      }else if(hasLegacy){
        if(ledger.original!==next)throw Error('Conflicting state copies');
        if(ledger.epoch!==process){ledger.epoch=process;bump();}
      }else if(ledger.epoch!==null&&ledger.epoch!==process){
        ledger.epoch=null;bump();
      }
      return {raw:ledger.raw,revision:ledger.revision,status:ledger.epoch===null?'ready':'pending'};
    },
    async replace(expected,next){
      calls.push('replace');
      if(ledger.epoch!==null)throw Error('not-ready');
      if(expected!==ledger.revision)throw Error('conflict');
      ledger.raw=next;bump();
      return {revision:ledger.revision};
    },
    close(){calls.push('close');}
  };
  return {...legacy,client,calls,ledger,current:()=>ledger.raw};
}
const pending=error=>error.code==='migration-pending';
const rawFixture=()=>JSON.stringify(fixture().store.load());

test('encrypted startup preserves exact bytes but waits for another process before accepting writes',async()=>{
  const raw=rawFixture(),m=migrationFixture(raw);
  await assert.rejects(m.store.openEncrypted(m.client),pending);
  assert.equal(m.current(),raw);
  assert.equal(m.values.has(format),false);
  assert.equal(m.values.get('astra-native-storage-v1'),'1');
  assert.throws(()=>m.store.save({}),/recovery/);
  const same=migrationFixture(null,m.ledger,'p1');
  await assert.rejects(same.store.openEncrypted(same.client),pending);
  const restarted=migrationFixture(null,m.ledger,'p2');
  const state=await restarted.store.openEncrypted(restarted.client);
  state.appearance='dark';
  await restarted.store.save(state);
  assert.equal(JSON.parse(m.current()).appearance,'dark');
  assert.equal(restarted.values.has(format),false);
});

test('legacy mismatch and invalid data stop without removal or replacement',async()=>{
  const raw=rawFixture();
  const conflict=migrationFixture(raw,{raw:'{}',original:null,epoch:null,revision:rev,count:1});
  await assert.rejects(conflict.store.openEncrypted(conflict.client),/Conflicting/);
  assert.equal(conflict.values.get(format),raw);
  assert.equal(conflict.current(),'{}');
  assert.throws(()=>conflict.store.save({}),/recovery/);
  const invalid=migrationFixture('{"journal":{"bad":{"note":"keep"}}}');
  await assert.rejects(invalid.store.openEncrypted(invalid.client),/recovery/);
  assert.equal(invalid.values.get(format),'{"journal":{"bad":{"note":"keep"}}}');
  assert.equal(invalid.current(),null);
});

test('interrupted cleanup retries and changed legacy is retained',async()=>{
  const raw=rawFixture(),m=migrationFixture(raw);
  m.localStorage.removeItem=()=>{throw Error('interrupted');};
  await assert.rejects(m.store.openEncrypted(m.client),/interrupted/);
  assert.equal(m.values.get(format),raw);
  const restarted=migrationFixture(raw,m.ledger,'p2');
  await assert.rejects(restarted.store.openEncrypted(restarted.client),pending);
  assert.equal(restarted.current(),raw);
  assert.equal(restarted.values.has(format),false);
  const clean=migrationFixture(null,m.ledger,'p3');
  await clean.store.openEncrypted(clean.client);
  const changed=migrationFixture(raw);
  const open=changed.client.open;
  changed.client.open=async(...args)=>{const result=await open(...args);changed.values.set(format,'{}');return result;};
  await assert.rejects(changed.store.openEncrypted(changed.client),/Legacy state changed/);
  assert.equal(changed.values.get(format),'{}');
  assert.equal(changed.current(),raw);
});

test('stale original after a later save never replaces current encrypted state',async()=>{
  const raw=rawFixture(),m=migrationFixture(raw);
  await assert.rejects(m.store.openEncrypted(m.client),pending);
  const confirmed=migrationFixture(null,m.ledger,'p2');
  const state=await confirmed.store.openEncrypted(confirmed.client);
  state.appearance='dark';await confirmed.store.save(state);
  const saved=m.current();
  const stale=migrationFixture(raw,m.ledger,'p3');
  await assert.rejects(stale.store.openEncrypted(stale.client),pending);
  assert.equal(stale.values.has(format),false);
  assert.equal(stale.current(),saved);
  const again=migrationFixture(null,m.ledger,'p4');
  assert.equal((await again.store.openEncrypted(again.client)).appearance,'dark');
  assert.equal(again.current(),saved);
});

test('failed authenticated open cannot remove legacy, and a missing vault cannot reset migrated state',async()=>{
  const raw=rawFixture(),m=migrationFixture(raw);
  m.client.open=async()=>{throw Error('read-back failed');};
  await assert.rejects(m.store.openEncrypted(m.client),/read-back/);
  assert.equal(m.values.get(format),raw);
  const missing=migrationFixture(raw);
  missing.values.set('astra-native-storage-v1','1');
  assert.throws(()=>missing.store.load(),/Native storage required/);
  await assert.rejects(missing.store.openEncrypted(missing.client),/missing/);
  assert.equal(missing.current(),null);
  assert.equal(missing.values.get(format),raw);
});

test('writes acknowledge in order, failed saves stop queued operations and preserve prior snapshot',async()=>{
  const m=migrationFixture(null);
  const state=await m.store.openEncrypted(m.client);
  state.appearance='dark';const first=m.store.save(state);
  state.appearance='light';const second=m.store.save(state);
  await Promise.all([first,second]);
  assert.equal(JSON.parse(m.current()).appearance,'light');
  let attempts=0;m.client.replace=async()=>{attempts++;throw Error('disk full');};
  state.appearance='dark';const failed=m.store.save(state);
  state.appearance='system';const queued=m.store.save(state);
  await assert.rejects(failed,/disk full/);
  await assert.rejects(queued,/disk full/);
  assert.equal(attempts,1);
  assert.equal(JSON.parse(m.current()).appearance,'light');
  assert.equal(m.values.has(format),false);
});

test('encrypted reset waits for acknowledgement, keeps v1 export compatibility',async()=>{
  const m=migrationFixture(null);
  const state=await m.store.openEncrypted(m.client);
  state.journal[day]=note;await m.store.save(state);
  assert.equal(m.store.importBackup(m.store.exportBackup(state)).journal[day].note,'Fixture');
  const cleared=await m.store.clear();
  assert.equal(Object.keys(cleared.journal).length,0);
  assert.deepEqual(JSON.parse(m.current()).journal,{});
  assert.equal(m.values.has(format),false);
});
