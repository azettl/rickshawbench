// Inspection preset 1. Keep the vehicle and its materials. Replace the studio.
function inspection({ THREE:T, root, scene, camera, renderer, floor }){
 for (const child of [...scene.children]) if(child!==floor && child!==root)scene.remove(child);
 scene.environment=null;
 scene.environmentIntensity=1;
 scene.background=new T.Color(0xe6e6e6);
 scene.overrideMaterial=null;
 floor.material=new T.MeshStandardMaterial({color:0xd9d9d9,roughness:1});
 renderer.autoClear=true;
 renderer.toneMapping=T.ACESFilmicToneMapping;
 renderer.toneMappingExposure=1.1;
 renderer.outputColorSpace=T.SRGBColorSpace;
 renderer.shadowMap.enabled=true;
 renderer.shadowMap.type=T.PCFShadowMap;
 renderer.shadowMap.autoUpdate=false;
 renderer.shadowMap.needsUpdate=true;
 const key=new T.DirectionalLight(0xfffaf4,2.1);
 key.position.set(3,6,-4);
 key.castShadow=true;
 Object.assign(key.shadow.camera,{left:-3,right:3,bottom:-3,top:3,near:0.1,far:16});
 key.shadow.mapSize.set(2048,2048);
 key.shadow.normalBias=.003;
 key.shadow.bias=-.00015;
 const fill=new T.DirectionalLight(0xe1ecff,1.3);
 fill.position.set(-4,3,3);
 scene.add(key,fill,new T.HemisphereLight(0xffffff,0xb8b8b8,1.7));
 const bounds=new T.Box3().setFromObject(root,true);
 const aim=bounds.getCenter(new T.Vector3());
 const size=bounds.getSize(new T.Vector3());
 // A single distance across azimuths. Fit even the nearest upper corner.
 const pitch=.16;
 camera.fov=31;camera.zoom=1;camera.aspect=16/9;
 camera.near=.04;camera.far=80;camera.filmOffset=0;camera.up.set(0,1,0);
 camera.clearViewOffset();
 const radius=Math.hypot(size.x,size.z)/2;
 const distance=radius+(size.y/2+radius*Math.sin(pitch))*1.07/Math.tan(camera.fov*Math.PI/360);
 return (index)=>{
  const angle=Math.PI*2*index/288+Math.PI/5;
  camera.position.set(Math.sin(angle)*Math.cos(pitch),Math.sin(pitch),-Math.cos(angle)*Math.cos(pitch)).multiplyScalar(distance).add(aim);
  camera.lookAt(aim);
 };
}
