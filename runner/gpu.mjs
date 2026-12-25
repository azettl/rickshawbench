// Isolated browser. Only the exact files in the job are served by Playwright.
// Stdout is a JPEG stream for a separate, networkless FFmpeg container.
import { chromium } from "playwright-core";
import { readFileSync as file, writeFileSync as save } from "node:fs";
import { once } from "node:events";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
const origin = "https://capture.invalid";
import { orbitSource } from "./orbit.mjs";
// GLTFLoader uses local blob URLs for images embedded in Blender exports.
function capturePolicy(hash, embeddedImages) {
	return `default-src 'none'; script-src 'self' 'sha256-${hash}'; style-src 'unsafe-inline'; connect-src 'self'${embeddedImages ? " blob:" : ""}; img-src blob: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`;
}

const rotation = process.argv[2] === "orbit-1";
const frames = rotation ? 288 : 900;
const measuring = process.argv[2] === "measure";
const probe = process.argv[2] === "probe";
const browser = await chromium.launch({
	executablePath:
		"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
	headless: true,
	chromiumSandbox: true,
	args: [
		"--disable-background-networking",
		"--disable-sync",
		"--disable-extensions",
		"--enable-gpu",
		"--use-angle=metal",
		"--no-first-run",
		"--disable-background-timer-throttling",
		"--host-resolver-rules=MAP * ~NOTFOUND",
		"--disable-webrtc",
	],
});
let invalid = false;
let sceneError = 65;
try {
	const ctx = await browser.newContext({
		serviceWorkers: "block",
		acceptDownloads: false,
		offline: true,
		viewport: rotation
			? { width: 960, height: 540 }
			: { width: 1920, height: 1080 },
	});
	const page = await ctx.newPage();
	const gpu = await page.evaluate(() => {
		const gl = document.createElement("canvas").getContext("webgl2");
		return gl?.getParameter(
			gl.getExtension("WEBGL_debug_renderer_info").UNMASKED_RENDERER_WEBGL,
		);
	});
	const platform = { gpu, browser: browser.version() };
	assert(
		/Apple M\d/.test(gpu) &&
			gpu.includes("Metal") &&
			!/swiftshader|software/i.test(gpu),
	);
	if (probe) console.log(JSON.stringify(platform));
	else {
		assert.deepEqual(platform, JSON.parse(file("platform.json")));
		const paths = [
			"index.html",
			"capture.js",
			"capture.json",
			"scene.js",
			"vendor/three.module.js",
			"vendor/three.core.js",
			"vendor/loaders/GLTFLoader.js",
			"vendor/utils/SkeletonUtils.js",
			"vendor/utils/BufferGeometryUtils.js",
		];
		const blender = JSON.parse(file("capture.json")).blender === true;
		if (blender) paths.push("rickshaw.glb");
		const resources = new Map(paths.map((name) => ["/" + name, file(name)]));
		if (rotation)
			assert.equal(resources.get("/capture.js").toString(), orbitSource());
		if (measuring) {
			const local = (name) => file(new URL(name, import.meta.url));
			const input = resources.get("/capture.js").toString();
			const preset = orbitSource();
			const legacy = input === local("studio.js").toString();
			assert(legacy || input === preset);
			const setup = legacy
				? input
						.slice(0, input.indexOf("if (recording) await post"))
						.replace(
							"await agent.build(ctx);",
							"await agent.build(ctx); const orbit=inspection(ctx);",
						)
						.replaceAll("1920", "960")
						.replaceAll("1080", "540")
						.replace("antialias: false", "antialias: true")
				: preset.slice(0, preset.indexOf("if (recording) await post"));
			const script = [
				legacy ? local("inspection.js") : "",
				local("measure.js"),
				setup,
				'await measure(ctx,orbit,report,settings.blender); } main().catch(e=>{console.error(e.message);post("invalid","")});',
			].join("\n");
			resources.set("/capture.js", Buffer.from(script));
			resources.set("/metrics.js", local("metrics.js"));
			resources.set(
				"/vendor/exporters/GLTFExporter.js",
				local("../node_modules/three/examples/jsm/exporters/GLTFExporter.js"),
			);
		}
		const map = resources
			.get("/index.html")
			.toString()
			.match(/<script type="importmap">([^<]+)<\/script>/)[1];
		const hash = createHash("sha256").update(map).digest("base64");
		const { promise, resolve, reject } = Promise.withResolvers();
		if (measuring)
			page.on("console", (msg) => {
				if (msg.type() === "error") console.error(msg.text().slice(0, 150));
			});
		if (blender)
			page.on("console", (msg) => {
				if (msg.type() === "error" && msg.text().startsWith("THREE.GLTFLoader: Couldn't load texture")) {
					invalid = false;
					reject(Error("Incomplete embedded material"));
				}
			});
		let inspection = null;
		const camera = [];
		ctx.on("page", () => reject(Error("Popup")));
		page.on("pageerror", () => reject(Error("Page error")));
		page.on("crash", () => {
			invalid = false;
			reject(Error("Crash"));
		});
		await ctx.route("**/*", async (r) => {
			const req = r.request(),
				url = new URL(req.url()),
				p = url.pathname;
			try {
				assert.equal(url.origin, origin);
				if (req.method() === "GET" && resources.has(p)) {
					const mime = p.endsWith(".html")
						? "text/html"
						: p.endsWith(".js")
							? "text/javascript"
							: p.endsWith(".glb")
								? "model/gltf-binary"
								: "application/json";
					await r.fulfill({
						status: 200,
						contentType: mime,
						body: resources.get(p),
						headers: {
							"Content-Security-Policy": capturePolicy(hash, measuring || blender),
						},
					});
					return;
				}
				if (p === "/favicon.ico") {
					await r.fulfill({ status: 204 });
					return;
				}
				assert.equal(req.method(), "POST");
				if (p === "/invalid" && !measuring) {
					const code = new Map([
						["GLB changed", 81],
						["GLB object count", 82],
						["GLB primitive count", 82],
						["GLB mismatch", 83],
						["invalid vehicle bounds", 84],
					]).get(req.postData());
					sceneError = code ?? 65;
					throw Error("Invalid scene");
				}
				if (measuring) {
					const body = req.postDataBuffer();
					if (p === "/portable" && !inspection) {
						assert(
							body.length < 100_000_000 &&
								body.toString("ascii", 0, 4) === "glTF",
						);
						save("portable.glb", body);
						inspection = true;
					} else if (p === "/metrics" && inspection) {
						assert(body.length < 65536);
						save("metrics.json", body);
						await r.fulfill({ status: 204 });
						resolve();
						return;
					} else throw Error("Invalid measurement");
				} else if (p === "/inspect" && !inspection) {
					const data = req.postDataJSON();
					assert(
						data.meshes > 0 &&
							data.materials > 0 &&
							data.revision === "188" &&
							data.bounds.length === 6 &&
							data.bounds.every(Number.isFinite),
					);
					inspection = {
						meshes: data.meshes,
						materials: data.materials,
						bounds: data.bounds,
						revision: data.revision,
					};
				} else if (
					p === "/frame/" + camera.length &&
					inspection &&
					camera.length < frames
				) {
					const pose = JSON.parse(url.searchParams.get("pose"));
					assert(pose.length === 18 && pose.every(Number.isFinite));
					const b = req.postDataBuffer();
					assert(
						b &&
							b.length < 10000000 &&
							b[0] === 255 &&
							b[1] === 216 &&
							b.at(-1) === 217,
					);
					if (!process.stdout.write(b)) await once(process.stdout, "drain");
					camera.push(pose);
				} else if (p === "/finish" && camera.length === frames) {
					save(
						"film.json",
						JSON.stringify({
							platform,
							inspection,
							camera,
							entry: "scene/index.html",
							fps: rotation ? 24 : 30,
							...(rotation ? { preset: "orbit-1" } : {}),
						}),
					);
					await r.fulfill({ status: 204 });
					resolve();
					return;
				} else throw Error("Invalid scene");
				await r.fulfill({ status: 204 });
			} catch (e) {
				reject(e);
				await r.abort().catch(() => {});
			}
		});
		invalid = true;
		await Promise.all([
			page.goto(origin + "/index.html?record", { waitUntil: "commit" }),
			promise,
		]);
	}
} catch {
	process.exitCode = invalid ? sceneError : 70;
} finally {
	await browser.close();
}
