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
  const reply=(kind,revision,payload='',index=port.sent.length-1)=>{
    const id=port.sent[index].split('|')[1];
    port.onmessage({data:'v1|'+id+'|'+kind+'|'+revision+'|'+payload});
  };
  return {port,client,reply};
}

test('native transport preserves exact raw snapshots and revision acknowledgements',async()=>{
  const {client,port,reply}=nativeFixture();
  const raw='{"note":"étoile|fixture"}',rev='a'.repeat(64);
  const initial=client.load();
  reply('loaded','-');
  assert.equal((await initial).raw,null);
  const save=client.replace(null,raw);
  assert.ok(port.sent[1].endsWith('|replace|-|'+raw));
  reply('saved',rev);
  assert.equal((await save).revision,rev);
  const load=client.load();
  reply('loaded',rev,raw);
  assert.equal((await load).raw,raw);
  client.close();
});

test('native client rejects concurrent writes and ignores stale replies',async()=>{
  const {client,reply}=nativeFixture();
  const first=client.load();
  await assert.rejects(client.replace(null,'{}'),/busy/);
  reply('loaded','-');
  await first;
  const second=client.replace(null,'{}');
  reply('loaded','-','',0);
  reply('saved','b'.repeat(64));
  assert.equal((await second).revision,'b'.repeat(64));
  client.close();
});

test('native failure and timeout never turn into defaults or retry writes',async()=>{
  const {client,port,reply}=nativeFixture();
  const first=client.load();
  reply('error','storage-failed');
  await assert.rejects(first,/storage-failed/);
  await assert.rejects(client.replace(null,'{}'),/recovery/);
  assert.equal(port.sent.length,1);
  client.close();
  const timed=nativeFixture(5);
  await assert.rejects(timed.client.replace(null,'{}'),/outcome unknown/);
  await assert.rejects(timed.client.load(),/recovery/);
  assert.equal(timed.port.sent.length,1);
  timed.client.close();
});

test('native conflict, malformed reply and invalid payload cannot be treated as saved',async()=>{
  const {client,port,reply}=nativeFixture();
  await assert.rejects(client.replace('bad','{}'),/revision/);
  await assert.rejects(client.replace(null,'[]'),/snapshot/);
  assert.equal(port.sent.length,0);
  const save=client.replace(null,'{}');
  reply('error','conflict');
  await assert.rejects(save,/conflict/);
  const load=client.load();
  reply('loaded','a'.repeat(64),'not JSON');
  await assert.rejects(load,/snapshot invalid/);
  await assert.rejects(client.load(),/recovery/);
  client.close();
});
