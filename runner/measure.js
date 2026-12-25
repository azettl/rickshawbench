import { GLTFExporter } from "three/addons/exporters/GLTFExporter.js";
import { geometry, distribution } from "./metrics.js";

// The exporter merges separate roughness and metalness maps with drawImage.
// Give it a canvas for byte-backed RGBA maps without touching the model pixels.
async function exportVehicle(T, root, exporter) {
	const converted = new Map(), restore = [];
	function drawable(map) {
		if (!map?.isDataTexture) return map;
		if (converted.has(map)) return converted.get(map);
		const { data, width, height } = map.image;
		if (map.format !== T.RGBAFormat || map.type !== T.UnsignedByteType ||
			!(data instanceof Uint8Array) || data.length !== width * height * 4)
			throw Error("Unsupported packed material texture");
		const canvas = document.createElement("canvas");
		canvas.width = width;
		canvas.height = height;
		const ctx = canvas.getContext("2d");
		ctx.putImageData(new ImageData(new Uint8ClampedArray(data), width, height), 0, 0);
		const copy = new T.Texture().copy(map);
		copy.source = new T.Source(canvas);
		converted.set(map, copy);
		return copy;
	}
	try {
		root.traverseVisible((node) => {
			for (const mat of [node.material].flat()) {
				if (!mat || mat.metalnessMap === mat.roughnessMap) continue;
				for (const key of ["metalnessMap", "roughnessMap"]) {
					const old = mat[key];
					if (!old?.isDataTexture) continue;
					restore.push(() => { mat[key] = old; });
					mat[key] = drawable(old);
				}
			}
		});
		return await exporter.parseAsync(root, { binary: true, onlyVisible: true });
	} finally {
		for (const reset of restore) reset();
	}
}

// Executed in the offline capture context with the verified studio and orbit.
async function measure(ctx, orbit, original, blender) {
	const { THREE: T, renderer, root, scene, camera, floor } = ctx;
	const vehicle = geometry(root),
		studio = geometry(scene);
	const size = new T.Box3().setFromObject(root, true).getSize(new T.Vector3());
	if (!vehicle.triangles || Math.min(...size.toArray()) < 0.001)
		throw Error("flat or empty vehicle");
	const gl = renderer.getContext();
	const sync = () =>
		gl.readPixels(0, 0, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4));
	const draw = (frame) => {
		orbit(frame);
		camera.updateProjectionMatrix();
		renderer.info.reset();
		renderer.render(scene, camera);
		sync();
		const { calls, triangles } = renderer.info.render;
		return { calls, triangles };
	};
	const box = new T.Box3().setFromObject(root, true);
	let clipped = false;
	const canvas = document.createElement("canvas");
	canvas.width = 240;
	canvas.height = 135;
	const compare = canvas.getContext("2d", { willReadFrequently: true });
	const pixels = () => {
		compare.drawImage(renderer.domElement, 0, 0, 240, 135);
		return compare.getImageData(0, 0, 240, 135).data;
	};
	const times = [],
		calls = [],
		tris = [],
		alone = [],
		views = [];
	for (let i = 0; i < 8; i++) draw(i * 36);
	for (let i = 0; i < 32; i++) {
		const start = performance.now();
		const info = draw(i * 9);
		times.push(Number((performance.now() - start).toFixed(3)));
		calls.push(info.calls);
		tris.push(info.triangles);
		camera.updateMatrixWorld();
		for (const x of [box.min.x, box.max.x])
			for (const y of [box.min.y, box.max.y])
				for (const z of [box.min.z, box.max.z]) {
					const v = new T.Vector3(x, y, z).project(camera);
					if (v.toArray().some((n) => !Number.isFinite(n) || Math.abs(n) > 1))
						clipped = true;
				}
		if (i % 8 === 0) views.push(pixels());
	}
	floor.visible = false;
	for (let i = 0; i < 32; i++) alone.push(draw(i * 9).calls);
	floor.visible = true;
	const binary = blender
		? await (await fetch("./rickshaw.glb")).arrayBuffer()
		: await exportVehicle(T, root, new GLTFExporter());
	const manager = new T.LoadingManager();
	let missing = false;
	manager.onError = () => {
		missing = true;
	};
	const copy = (await new GLTFLoader(manager).parseAsync(binary, "")).scene;
	if (missing) throw Error("portable texture missing");
	const reloaded = geometry(copy);
	const bounds = new T.Box3().setFromObject(copy, true);
	const drift = Math.max(
		...[...bounds.min.toArray(), ...bounds.max.toArray()].map((v, i) =>
			Math.abs(v - original.bounds[i]),
		),
	);
	root.visible = false;
	scene.add(copy);
	const differences = views.map((view, i) => {
		draw(i * 72);
		const after = pixels();
		let delta = 0;
		for (let j = 0; j < view.length; j++) delta += Math.abs(after[j] - view[j]);
		return Number((delta / (240 * 135 * 3 * 255)).toFixed(6));
	});
	const flags = [];
	if (clipped) flags.push("framing");
	if (drift > 0.015) flags.push("bounds");
	if (
		vehicle.triangles !== reloaded.triangles ||
		vehicle.instances !== reloaded.instances
	)
		flags.push("geometry");
	if (Math.max(...differences) > 0.025) flags.push("appearance");
	if (!alone.every((n) => n > 0)) flags.push("empty_view");
	if (vehicle.materials !== reloaded.materials) flags.push("material_count");
	await post("portable", binary);
	await post(
		"metrics",
		JSON.stringify({
			original,
			vehicle,
			studio,
			reloaded,
			flags,
			drift,
			differences,
			sample: {
				width: 960,
				height: 540,
				warmup: 8,
				frame_ms: distribution(times),
				scene_calls: distribution(calls),
				scene_triangles: distribution(tris),
				vehicle_calls: distribution(alone),
			},
		}),
	);
}
