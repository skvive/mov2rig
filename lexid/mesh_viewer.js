import * as T from "three";
import {GLTFLoader} from "three/examples/jsm/loaders/GLTFLoader.js";
import {OrbitControls} from "three/examples/jsm/controls/OrbitControls.js";
const $=id=>document.getElementById(id);
const scene=new T.Scene();scene.background=new T.Color(0x202b3c);
const renderer=new T.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));$("stage").append(renderer.domElement);
const cam=new T.PerspectiveCamera(42,1,.01,1000);
const orbit=new OrbitControls(cam,renderer.domElement);orbit.enableDamping=true;
scene.add(new T.HemisphereLight(0xffffff,0x75849b,2.2));
const lamp=new T.DirectionalLight(0xfff4e4,2.6);lamp.position.set(4,6,7);scene.add(lamp);
const fill=new T.DirectionalLight(0x9bdfff,1.4);fill.position.set(-5,3,-4);scene.add(fill);
let root=null,mixer=null,action=null,clips=[],duration=0,t=0,playing=false,busy=false,meshCount=0,skinCount=0;
const manager=new T.LoadingManager();manager.setURLModifier(u=>{if(/^(data|blob):/.test(u))return u;throw Error("외부 리소스는 허용하지 않습니다.")});
const loader=new GLTFLoader(manager);
function status(s){$("status").textContent=s}
function dispose(obj){if(!obj)return;const textures=new Set(),materials=new Set(),geometries=new Set();obj.traverse(o=>{if(o.isMesh){geometries.add(o.geometry);for(const m of Array.isArray(o.material)?o.material:[o.material]){materials.add(m);for(const v of Object.values(m))if(v?.isTexture)textures.add(v)}}});textures.forEach(x=>x.dispose());materials.forEach(x=>x.dispose());geometries.forEach(x=>x.dispose());scene.remove(obj)}
function check(buffer){const d=new DataView(buffer);if(buffer.byteLength<20||d.getUint32(0,true)!==0x46546c67||d.getUint32(4,true)!==2||d.getUint32(8,true)!==buffer.byteLength)throw Error("GLB v2 형식이 아닙니다.");
 const n=d.getUint32(12,true);if(d.getUint32(16,true)!==0x4e4f534a||n>buffer.byteLength-20)throw Error("GLB JSON 손상");
 const g=JSON.parse(new TextDecoder().decode(new Uint8Array(buffer,20,n)));for(const k of ["images","buffers"])for(const v of g[k]||[])if(v.uri&&!v.uri.startsWith("data:"))throw Error("내장 리소스만 지원합니다.");
}
function home(){if(!root){cam.position.set(0,1,4);orbit.target.set(0,1,0);orbit.update();return}
 const box=new T.Box3().setFromObject(root),c=box.getCenter(new T.Vector3()),size=box.getSize(new T.Vector3()),r=Math.max(size.length(),.01);cam.near=Math.max(r/1000,.0001);cam.far=r*100;cam.position.copy(c).add(new T.Vector3(0,r*.14,r*1.2));cam.updateProjectionMatrix();orbit.target.copy(c);orbit.update();
}
function show(s){t=Math.min(duration,Math.max(0,s));if(action){action.reset().play();mixer.setTime(t)}$("time").value=t;$("clock").textContent=t.toFixed(2)+" / "+duration.toFixed(2)+"s"}
function stop(){playing=false;$("play").textContent="재생"}
function selectClip(i){stop();mixer.stopAllAction();action=mixer.clipAction(clips[i]);action.setLoop(T.LoopOnce,1);action.clampWhenFinished=true;duration=clips[i].duration;$("time").max=duration;$("time").disabled=duration<=0;$("play").disabled=duration<=0;show(0)}
$("file").onchange=async()=>{const f=$("file").files[0];if(!f||busy)return;busy=true;$("file").disabled=true;stop();status("로딩 중: "+f.name);
 try{if(f.size>200*1024*1024)throw Error("200MB 이하 GLB를 사용하세요.");const data=await f.arrayBuffer();check(data);const gltf=await loader.parseAsync(data,"");if(mixer)mixer.stopAllAction();dispose(root);root=gltf.scene;scene.add(root);root.traverse(o=>{if(o.isMesh)o.frustumCulled=false});meshCount=skinCount=0;root.traverse(o=>{if(o.isMesh)meshCount++;if(o.isSkinnedMesh)skinCount++});mixer=new T.AnimationMixer(root);clips=gltf.animations;action=null;duration=t=0;$("clip").replaceChildren();clips.forEach((c,i)=>{const o=document.createElement("option");o.value=i;o.textContent=c.name||"Clip "+(i+1);$("clip").append(o)});$("clip").disabled=!clips.length;$("play").disabled=true;$("time").disabled=true;if(clips.length)selectClip(0);else show(0);home();status(f.name+" | 메시 "+meshCount+" · 스킨 "+skinCount+" · 클립 "+clips.length);window.lexidQA={getState:()=>({meshCount,skinCount,clips:clips.length,duration,time:t})};}
 catch(e){status("오류: "+e.message)}finally{busy=false;$("file").disabled=false}};
$("clip").onchange=()=>selectClip(Number($("clip").value));$("time").oninput=()=>{stop();show(Number($("time").value))};$("play").onclick=()=>{if(playing){stop();return}if(t>=duration)show(0);playing=true;$("play").textContent="일시정지";};$("home").onclick=home;
function resize(){const el=$("stage");renderer.setSize(el.clientWidth,el.clientHeight,false);cam.aspect=el.clientWidth/Math.max(el.clientHeight,1);cam.updateProjectionMatrix()}new ResizeObserver(resize).observe($("stage"));home();resize();let prev=performance.now();renderer.setAnimationLoop(now=>{const dt=Math.max(0,Math.min(.1,(now-prev)/1000));prev=now;if(playing){show(t+dt);if(t>=duration)stop()}orbit.update();renderer.render(scene,cam)});
