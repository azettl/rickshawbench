import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { orbitSource } from "../runner/orbit.mjs";

function fixture(split) {
	const positions = new Float32Array([
		0, 0, 0, 1, 0, 0, 0, 1, 1, 1, 0, 0, 1, 1, 1, 0, 1, 1,
	]);
	const meta = {
		asset: { version: "2.0" },
		buffers: [{ byteLength: 72 }],
		bufferViews: [{ buffer: 0, byteLength: 72 }],
		accessors: [0, 1].map((i) => ({
			bufferView: 0,
			componentType: 5126,
			type: "VEC3",
			byteOffset: i * 36,
			count: 3,
			min: [0, 0, 0],
			max: [1, 1, 1],
		})),
		materials: [{}, {}],
		meshes: [
			{
				primitives: [
					{ attributes: { POSITION: 0 }, material: 0 },
					...(split ? [{ attributes: { POSITION: 1 }, material: 1 }] : []),
				],
			},
		],
		nodes: [{ mesh: 0 }],
		scenes: [{ nodes: [0] }],
		scene: 0,
	};
	let json = JSON.stringify(meta);
	while (json.length % 4) json += " ";
	const u32 = (...nums) => Buffer.from(new Uint32Array(nums).buffer);
	const data = Buffer.concat([
		u32(0x46546c67, 2, 28 + json.length + 72, json.length, 0x4e4f534a),
		Buffer.from(json),
		u32(72, 0x004e4942),
		Buffer.from(positions.buffer),
	]);
	return new GLTFLoader().parseAsync(
		data.buffer.slice(data.byteOffset, data.byteOffset + data.byteLength),
		"",
	);
}

// Exercise the shipped studio check without rendering or executing submitted code.
for (const [version, source] of [
	[
		"film",
		readFileSync(new URL("../runner/studio.js", import.meta.url), "utf8"),
	],
	["orbit", orbitSource()],
]) {
	const guard = Function(
		source.slice(
			source.indexOf("function guardExport"),
			source.indexOf("async function main"),
		) + "return guardExport",
	)();
	for (const split of [false, true])
		test(
			version + " validates one object with " + (split ? 2 : 1) + " primitives",
			async () => {
				const gltf = await fixture(split);
				const root = new THREE.Group();
				root.add(gltf.scene);
				assert.throws(() => guard(root, gltf, { meshes: 2 }), /object count/);
				const verify = guard(root, gltf, { meshes: 1 });
				verify();
				const parts = [];
				root.traverse((o) => {
					if (o.isMesh) parts.push(o);
				});
				assert.equal(parts.length, split ? 2 : 1);
				const mesh = parts[0],
					parent = mesh.parent;
				parent.remove(mesh);
				assert.throws(verify, /GLB changed/);
				parent.add(mesh);
				const extra = mesh.clone();
				root.add(extra);
				assert.throws(verify, /GLB changed/);
				root.remove(extra);
				mesh.position.x = 0.1;
				root.updateMatrixWorld(true);
				assert.throws(verify, /GLB changed/);
				mesh.position.x = 0;
				root.updateMatrixWorld(true);
				verify();
				mesh.geometry.attributes.position.array[0] += 0.1;
				assert.throws(verify, /GLB changed/);
			},
		);
}
