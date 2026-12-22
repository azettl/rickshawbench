// Isolated browser. Only the exact files in the job are served by Playwright.
// Stdout is a JPEG stream for a separate, networkless FFmpeg container.
import { chromium } from "playwright-core";
import { readFileSync as file, writeFileSync as save } from "node:fs";
import { once } from "node:events";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
const origin = "https://capture.invalid";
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
try {
	const ctx = await browser.newContext({
		serviceWorkers: "block",
		acceptDownloads: false,
		offline: true,
		viewport: { width: 1920, height: 1080 },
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
		if (JSON.parse(file("capture.json")).blender) paths.push("rickshaw.glb");
		const resources = new Map(paths.map((name) => ["/" + name, file(name)]));
		const map = resources
			.get("/index.html")
			.toString()
			.match(/<script type="importmap">([^<]+)<\/script>/)[1];
		const hash = createHash("sha256").update(map).digest("base64");
		const { promise, resolve, reject } = Promise.withResolvers();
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
							"Content-Security-Policy": `default-src 'none'; script-src 'self' 'sha256-${hash}'; style-src 'unsafe-inline'; connect-src 'self'; img-src blob: data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'`,
						},
					});
					return;
				}
				if (p === "/favicon.ico") {
					await r.fulfill({ status: 204 });
					return;
				}
				assert.equal(req.method(), "POST");
				if (p === "/inspect" && !inspection) {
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
					camera.length < 900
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
				} else if (p === "/finish" && camera.length === 900) {
					save(
						"film.json",
						JSON.stringify({
							platform,
							inspection,
							camera,
							entry: "scene/index.html",
							fps: 30,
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
	process.exitCode = invalid ? 65 : 70;
} finally {
	await browser.close();
}
