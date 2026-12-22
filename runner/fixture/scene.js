// The camera and lighting are part of the test submission.
export function build({ THREE: T, root, scene, floor }) {
	const finishes = new Map();
	for (const [shape, color, pos, size, rot] of PARTS) {
		if (!finishes.has(color))
			finishes.set(color, new T.MeshStandardMaterial({ color: "#" + color }));
		const geometry =
			shape === "box"
				? new T.BoxGeometry()
				: new T.CylinderGeometry(1, 1, 1, 32);
		const part = new T.Mesh(geometry, finishes.get(color));
		part.scale.set(...size);
		part.rotation.set(...rot);
		part.position.set(...pos);
		root.add(part);
	}
	if (!floor) scene.background = new T.Color(0xdad7ca);
	const sky = new T.HemisphereLight(0xfffcf4, 0x939cb8, 1.9);
	const sun = new T.DirectionalLight(0xfff0d7, 2.6);
	sun.position.set(3, 5, -4);
	const rim = new T.DirectionalLight(0xe4efff, 2.3);
	rim.position.set(-4, 3, 2);
	scene.add(sky, sun, rim);
	if (floor) return;
	const shadow = document.createElement("canvas");
	shadow.width = shadow.height = 128;
	const g = shadow.getContext("2d"),
		v = g.createRadialGradient(64, 64, 5, 64, 64, 64);
	v.addColorStop(0, "rgba(22,16,8,.95)");
	v.addColorStop(0.6, "rgba(22,16,8,.54)");
	v.addColorStop(1, "rgba(22,16,8,0)");
	g.fillStyle = v;
	g.fillRect(0, 0, 128, 128);
	const pad = new T.Mesh(
		new T.PlaneGeometry(3.1, 4.7),
		new T.MeshBasicMaterial({
			map: new T.CanvasTexture(shadow),
			transparent: true,
		}),
	);
	pad.rotation.x = -Math.PI / 2;
	pad.position.y = -0.002;
	scene.add(pad);
}
export function frame({ camera }, t) {
	const smooth = (x) => x * x * (3 - 2 * x);
	const angle = 0.76 + Math.PI * 2 * smooth(Math.min(1, t / 23));
	const r = 4.5 + 0.24 * Math.cos(t * 0.43);
	if (t < 23) {
		camera.position.set(
			r * Math.sin(angle),
			1.63 + 0.59 * Math.sin(0.51 * t),
			-r * Math.cos(angle),
		);
		camera.lookAt(0, 0.92, 0);
	} else {
		const s = smooth((t - 23) / 7);
		camera.position.set(1.63 - 0.33 * s, 1.3, -0.24 + 0.61 * s);
		camera.lookAt(0, 0.92, 0.35 + 0.44 * s);
	}
}
