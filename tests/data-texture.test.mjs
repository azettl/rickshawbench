import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import * as T from "three";

const source = readFileSync(new URL("../runner/measure.js", import.meta.url), "utf8");
const exportVehicle = Function("document", "ImageData",
	source.slice(source.indexOf("async function exportVehicle"),source.indexOf("// Executed")) +
	"return exportVehicle")({
	createElement: () => ({ getContext() { return {putImageData: x => {this.pixels = x.data;}}; } }),
}, class { constructor(data) { this.data = data; } });

test("separate RGBA data maps preserve channels and restore originals on failure", async () => {
	const map = new T.DataTexture(new Uint8Array([33, 72, 81, 255]), 1, 1);
	map.repeat.set(3, 5);
	const material = new T.MeshStandardMaterial({roughnessMap: map});
	const root = new T.Mesh(new T.BoxGeometry(), material);
	await assert.rejects(exportVehicle(T, root, { async parseAsync() {
		const temp = material.roughnessMap;
		assert.deepEqual([...temp.image.pixels], [...map.image.data]);
		assert.deepEqual(temp.repeat.toArray(), [3, 5]);
		assert.equal(temp.flipY, map.flipY);
		throw Error("test export failure");
	}}), /test export failure/);
	assert.equal(material.roughnessMap, map);
	material.metalnessMap = map;
	await exportVehicle(T, root, {async parseAsync() {
		assert.equal(material.roughnessMap, map);
		assert.equal(material.metalnessMap, map);
	}});
	material.metalnessMap = null;
	map.type = T.FloatType;
	await assert.rejects(exportVehicle(T,root,{}), /Unsupported packed/);
	assert.equal(material.roughnessMap, map);
});
