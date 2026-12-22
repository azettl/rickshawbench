import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const post = async (path, body) => {
	const response = await fetch("/" + path, { method: "POST", body });
	if (!response.ok) throw Error(path);
};

async function main() {
	const settings = await (await fetch("./capture.json")).json();
	const recording = new URL(location.href).searchParams.has("record");
	const renderer = new THREE.WebGLRenderer({
		antialias: false,
		preserveDrawingBuffer: true,
	});
	renderer.setSize(1920, 1080, false);
	document.body.append(renderer.domElement);
	const scene = new THREE.Scene();
	const camera = new THREE.PerspectiveCamera(42, 16 / 9, 0.02, 120);
	const root = new THREE.Group();
	root.name = "Rickshaw";
	scene.add(root);
	let exported;
	if (settings.blender) {
		const gltf = await new GLTFLoader().loadAsync("./rickshaw.glb");
		exported = gltf.scene;
		root.add(exported);
	}
	const agent = await import("./scene.js");
	const ctx = { THREE, scene, camera, root, renderer };
	await agent.build(ctx);
	if (
		root.name !== "Rickshaw" ||
		root.parent !== scene ||
		(exported && exported.parent !== root)
	)
		throw Error("root");
	root.updateMatrixWorld(true);
	let meshes = 0;
	const materials = new Set();
	root.traverse((obj) => {
		if (obj.isCamera || obj.isLight)
			throw Error("Keep lighting and camera outside Rickshaw");
		if (!obj.isMesh) return;
		if (!obj.geometry.attributes.position?.count || !obj.material)
			throw Error("geometry");
		meshes++;
		for (const m of [obj.material].flat()) materials.add(m.uuid);
		if (!obj.matrixWorld.elements.every(Number.isFinite))
			throw Error("transform");
	});
	const aabb = new THREE.Box3().setFromObject(root, true);
	const bounds = [...aabb.min.toArray(), ...aabb.max.toArray()];
	if (
		!meshes ||
		!materials.size ||
		!bounds.every(Number.isFinite) ||
		Math.abs(aabb.min.y) > 0.015 ||
		aabb
			.getSize(new THREE.Vector3())
			.toArray()
			.some((v) => v <= 0)
	)
		throw Error("invalid vehicle bounds");
	if (
		settings.blender &&
		(meshes !== settings.meshes ||
			materials.size < settings.materials ||
			bounds.some((v, i) => Math.abs(v - settings.bounds[i]) > 0.015))
	)
		throw Error("GLB mismatch");
	const report = {
		meshes,
		materials: materials.size,
		bounds,
		revision: THREE.REVISION,
	};
	if (recording) await post("inspect", JSON.stringify(report));
	function render(frame) {
		agent.frame(ctx, frame / 30, frame);
		camera.updateProjectionMatrix();
		renderer.render(scene, camera);
	}
	if (!recording) {
		const start = performance.now();
		renderer.setAnimationLoop(() =>
			render(Math.floor((performance.now() - start) * 0.03) % 900),
		);
		return;
	}
	for (let i = 0; i < 900; i++) {
		render(i);
		const jpeg = await new Promise((resolve) =>
			renderer.domElement.toBlob(resolve, "image/jpeg", 0.965),
		);
		if (!jpeg) throw Error("no pixels");
		const pose = [...camera.matrixWorld.elements, camera.fov, camera.zoom];
		await post(
			"frame/" + i + "?pose=" + encodeURIComponent(JSON.stringify(pose)),
			jpeg,
		);
	}
	await post("finish", "");
}
main().catch(async (err) => {
	console.error(err);
	if (location.search.includes("record")) await post("invalid", "");
});
