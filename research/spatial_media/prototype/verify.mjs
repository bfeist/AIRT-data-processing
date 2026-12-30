// Check embedded module linkage and pure projection math without a DOM or GPU.
// Run with node --experimental-vm-modules from the repository root.
import vm from "node:vm";
import fs from "node:fs";
import assert from "node:assert/strict";
const base="research/spatial_media/prototype/";
const page=fs.readFileSync(base+"Station-7.html","utf8");
const content=type=>page.split('<script type="'+type+'">')[1].split('</script>')[0];
const modules=JSON.parse(content("importmap")).imports;
const core=new vm.SourceTextModule(Buffer.from(modules.core.split(',')[1],'base64').toString());
const three=new vm.SourceTextModule(Buffer.from(modules.three.split(',')[1],'base64').toString());
const app=new vm.SourceTextModule(content('module'));
await app.link(name=>({three,core}[name]));
await three.evaluate();
const THREE=three.namespace;
assert.equal(THREE.REVISION,'187');
const source=content('module');
const mediaTag=page.match(/<video\b[^>]*>/)[0];
assert.ok(!/\bmuted\b/.test(mediaTag));
assert.ok(page.includes('id="mute"') && page.includes('id="volume"'));
const video={volume:1,muted:false};
const controls={mute:{setAttribute(){}},volume:{}};
const setup=source.slice(source.indexOf('  const volume=$'),source.indexOf('  $("skip").onclick'));
vm.runInNewContext(setup,{video,$:key=>controls[key],icon:()=>{}});
controls.volume.value="35";
controls.volume.oninput();
video.onvolumechange();
controls.mute.onclick();
video.onvolumechange();
assert.equal(video.muted,true);
assert.equal(controls.volume.value,0);
controls.mute.onclick();
video.onvolumechange();
assert.equal(video.muted,false);
assert.equal(controls.volume.value,35);
controls.volume.value="0";
controls.volume.oninput();
video.onvolumechange();
controls.mute.onclick();
assert.equal(video.volume,.35);
const fn=(first,last)=>source.slice(source.indexOf('function '+first),source.indexOf(last,source.indexOf('function '+first)));
const track=JSON.parse(content("module").split(", track=")[1].split(", stills=")[0]);
assert.deepEqual(track,JSON.parse(fs.readFileSync('MISSION_DATA/15/catalog/spatial_media/station7_track.json')));
const fps=30000/1001;
const historyFrames=JSON.parse(content("module").split(", stills=")[1].split(";")[0]).map(([id])=>({id,time:id/fps,mesh:{}}));
const {basis,getPose,showHistory}=vm.runInNewContext([fn("getPose","const film"),fn("showHistory","function render"),'({basis,getPose,showHistory})'].join('\n'),{track,THREE,historyFrames,rad:Math.PI/180,fps,clamp:(a,b,c)=>Math.min(c,Math.max(a,b))});
let n=0;
for(let i=0;i<8541;i++){
 const t=i/fps;
 const p=getPose(t);
 const m=basis(p);
 const d=new THREE.Vector3(0,0,1).applyMatrix3(m);
 assert.ok(Math.abs(Math.atan2(d.x,-d.z)*180/Math.PI-p[0])<1e-7);
 assert.ok(Math.abs(Math.asin(d.y)*180/Math.PI-p[1])<1e-7);
 assert.ok(Math.abs(m.determinant()+1)<1e-6);
 if(p[4]==0)n++;
 if(i%5===0)assert.ok(Math.abs(p[3]-track[i/5][3])<1e-7);
}
for(let i=0;i<8541;i++){
 const target=(i*7919)%8541;
 showHistory(target/fps,true);
 for(const f of historyFrames)assert.equal(f.mesh.visible,target>=f.id);
}
showHistory(283,false);
assert.ok(historyFrames.every(f=>!f.mesh.visible));
console.log("linked modules, Three r"+THREE.REVISION+", 8541 poses and seeks pass, "+n+" unplaced frames, "+historyFrames.length+" history snapshots");
