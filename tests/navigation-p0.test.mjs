import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const app=readFileSync(new URL('../app/src/main/assets/app.js',import.meta.url),'utf8');
test('Navigation remembers logical route scroll and defers restoration until data is available',()=>{
 const source=app.slice(app.indexOf('  const routeScrollPositions='),app.indexOf('  if(webRouting&&'));
 const api=new Function('window', 'let activeTab="today",profileScreen="overview",selected="2026-11-23",busy=false;'+source+
  ';return {rememberRouteScroll,requestRouteScroll,restoreRouteScroll,setRoute(tab,screen,day){activeTab=tab;profileScreen=screen;selected=day;},setBusy(value){busy=value;}};');
 const win={scrollY:240,scrollTo({top}){this.scrollY=top;}},nav=api(win);
 nav.rememberRouteScroll();nav.setRoute('profile','overview','2026-11-23');nav.requestRouteScroll();nav.restoreRouteScroll();assert.equal(win.scrollY,0);
 win.scrollY=120;nav.rememberRouteScroll();nav.setRoute('today','overview','2026-11-23');
 nav.setBusy(true);nav.requestRouteScroll();nav.restoreRouteScroll();assert.equal(win.scrollY,240);
 win.scrollY=0;nav.rememberRouteScroll();nav.setBusy(false);nav.restoreRouteScroll();assert.equal(win.scrollY,240);
 nav.setRoute('profile','overview','2026-11-23');nav.requestRouteScroll();nav.restoreRouteScroll();assert.equal(win.scrollY,120);
});
test('Monthly refresh reuses cached data, coalesces pending requests and skips obsolete calculations',()=>{
 const source=app.slice(app.indexOf('  let pendingMonthKey=null;'),app.indexOf('  function selectDay('));
 const factory=new Function('env', 'let {state,month,cache,E,render,setTimeout}=env;let calcToken=0,error="",result=null,busy=false,diagnosticsEnabled=false;'+source+
 ';return {refresh,setMonth(m){month=m;},get(){return {result,busy,error};}};');
 const queue=[],calls=[],renders=[],state={profile:{date:'2004-01-01'},mode:'tropical',orb:'auto'};
 let api;api=factory({state,month:new Date(2026,10,1),cache:new Map(),E:{calculateMonth(p,y,m){calls.push(m);return {month:m};}},render(){renders.push(api.get().busy);},setTimeout(fn){queue.push(fn);}});
 api.refresh();api.refresh();assert.equal(queue.length,1);
 api.setMonth(new Date(2026,11,1));api.refresh();assert.equal(queue.length,2);
 queue.shift()();assert.deepEqual(calls,[]);
 queue.shift()();assert.deepEqual(calls,[12]);assert.equal(api.get().busy,false);
 const n=renders.length;api.refresh();assert.equal(queue.length,0);assert.deepEqual(renders.slice(n),[false]);assert.equal(api.get().result.month,12);
});
