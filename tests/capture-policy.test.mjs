import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";

const source = readFileSync(new URL("../runner/gpu.mjs", import.meta.url), "utf8");
const policy = Function(
	source.slice(source.indexOf("function capturePolicy"), source.indexOf("const rotation =")) +
		"return capturePolicy",
)();

test("embedded material requests stay local to the capture", () => {
	for (const embedded of [true, false]) {
		const rules = policy("example", embedded).split("; ");
		const connect = rules.find((r) => r.startsWith("connect-src"));
		assert.equal(connect, embedded ? "connect-src 'self' blob:" : "connect-src 'self'");
		assert.ok(rules.includes("img-src blob: data:"));
		assert.ok(rules.includes("default-src 'none'"));
		assert.ok(rules.includes("script-src 'self' 'sha256-example'"));
	}
	assert.match(source, /capturePolicy\(hash, measuring \|\| blender\)/);
});
