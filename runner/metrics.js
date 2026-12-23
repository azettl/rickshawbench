// Geometry in visible vehicle nodes. Count each instance once, even when
// instances share a vertex buffer. Renderer statistics below count actual draws.
export function geometry(root) {
	let meshes = 0,
		instances = 0,
		triangles = 0,
		vertices = 0;
	const materials = new Set();
	root.traverseVisible((node) => {
		if (!node.isMesh) return;
		const mats = [node.material].flat().filter((m) => m.visible);
		if (!mats.length) return;
		const g = node.geometry,
			n = node.isInstancedMesh ? node.count : 1;
		const count = g.index?.count ?? g.attributes.position.count;
		const draw = g.drawRange;
		const groups = Array.isArray(node.material)
			? g.groups
			: [{ start: 0, count, materialIndex: 0 }];
		let faces = 0;
		for (const group of groups) {
			const m = Array.isArray(node.material)
				? node.material[group.materialIndex]
				: node.material;
			if (!m?.visible) continue;
			materials.add(m);
			const from = Math.max(group.start, draw.start);
			const to = Math.min(
				count,
				group.start + group.count,
				draw.start + draw.count,
			);
			faces += Math.floor(Math.max(0, to - from) / 3);
		}
		if (!faces || !n) return;
		meshes++;
		instances += n;
		vertices += g.attributes.position.count * n;
		triangles += faces * n;
	});
	return { meshes, instances, triangles, vertices, materials: materials.size };
}

export function distribution(values) {
	const sorted = [...values].sort((a, b) => a - b);
	const at = (q) => sorted[Math.ceil(q * sorted.length) - 1];
	return { n: sorted.length, p10: at(0.1), median: at(0.5), p90: at(0.9) };
}
