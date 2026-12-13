import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
const app=readFileSync(new URL('../app/src/main/assets/app.js',import.meta.url),'utf8');
const java=readFileSync(new URL('../app/src/main/java/org/astra/publicapp/MainActivity.java',import.meta.url),'utf8');
test('Android only republishes changed safe area and theme, and restores insets on page load',()=>{
 assert.match(java,/if \(signature\.equals\(publishedSafeArea\)\) return;/);
 assert.match(java,/publishedSafeArea = null;\s*publishSafeArea\(\);/);
 assert.match(java,/if \(appliedDarkMode != null && appliedDarkMode == dark\) return;/);
 assert.match(java,/if \(root\.getPaddingBottom\(\) != imeBottom\)/);
});
test('Swipe frame probe is opt-in and stops after completion',async()=>{
 const source=app.slice(app.indexOf('  function observeSwipeFrames('),app.indexOf("  let activeTab = 'today';"));
 const queue=new Map(),samples=[];
 let id=0;
 const window={requestAnimationFrame(fn){queue.set(++id,fn);return id;},cancelAnimationFrame(n){queue.delete(n);}};
 const run=new Function('window','document','recordPerformance','let diagnosticsEnabled=false;'+source+';return {observeSwipeFrames,enable(){diagnosticsEnabled=true;}};')(window,{hidden:false},(label,ms)=>samples.push({label,ms}));
 let finish;const animation={finished:new Promise(resolve=>{finish=resolve;})};
 run.observeSwipeFrames(animation);assert.equal(queue.size,0);
 run.enable();run.observeSwipeFrames(animation);assert.equal(queue.size,1);
 const frame=t=>{const [key,fn]=queue.entries().next().value;queue.delete(key);fn(t);};
 frame(0);frame(16.7);frame(33.4);
 assert.equal(samples.length,2);assert.ok(samples.every(x=>Math.abs(x.ms-16.7)<1e-8));
 finish();await animation.finished;assert.equal(queue.size,0);
});
