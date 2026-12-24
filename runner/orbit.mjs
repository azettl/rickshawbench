// Bundle the existing inspection preset into a standalone, offline scene.
// Both capture modes use the same Blender export checks.
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { pathToFileURL } from "node:url";
const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");

export function orbitSource() {
	let studio = read("studio.js");
	function replace(before, after) {
		assert.equal(studio.split(before).length, 2, before);
		studio = studio.replace(before, after);
	}
	replace(
		"// The agent controls lights, floor material and camera. Keep the background\n\t// and floor geometry under the same controller for every submission.",
		"// Orbit-1 supplies the entire studio.",
	);
	replace(
		"await agent.build(ctx);",
		`await agent.build({THREE,root});
 if (scene.children.length !== 2 || !floor.visible) throw Error("Unexpected studio changes");`,
	);
	replace(
		'if (recording) await post("inspect", JSON.stringify(report));',
		'const orbit = inspection(ctx);\n\tif (recording) await post("inspect", JSON.stringify(report));',
	);
	replace("agent.frame(ctx, frame / 30, frame);", "orbit(frame);");
	replace("0.03) % 900", "0.024) % 288");
	replace("i < 900", "i < 288");
	replace("antialias: false", "antialias: true");
	return (
		read("inspection.js") +
		"\n" +
		studio.replaceAll("1920", "960").replaceAll("1080", "540")
	);
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url)
	process.stdout.write(orbitSource());
