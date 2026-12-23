import test from "node:test";
import assert from "node:assert/strict";
import * as T from "three";
import { geometry, distribution } from "../runner/metrics.js";
test("indexed instances, hidden geometry, material visibility and draw ranges", () => {
	const group = new T.Group();
	const a = new T.InstancedMesh(
		new T.BoxGeometry(),
		new T.MeshStandardMaterial(),
		3,
	);
	const b = new T.Mesh(
		new T.PlaneGeometry().toNonIndexed(),
		new T.MeshBasicMaterial(),
	);
	group.add(a, b);
	assert.equal(geometry(group).triangles, 38);
	b.visible = false;
	assert.equal(geometry(group).triangles, 36);
	a.geometry.setDrawRange(0, 6);
	assert.equal(geometry(group).triangles, 6);
	a.material.visible = false;
	assert.equal(geometry(group).triangles, 0);
	assert.equal(distribution([2, 10, 1]).median, 2);
});
