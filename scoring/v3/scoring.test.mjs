import assert from "node:assert/strict";
import test from "node:test";
import { example, replay } from "./example.mjs";
import { fit } from "./bradley-terry.ts";

test("synthetic score, uncertainty and provisional positions", () => {
	const rows = replay(example());
	assert.deepEqual(
		rows.map((r) => [
			r.configuration,
			r.position,
			(r.score * 100).toFixed(1),
			r.used,
		]),
		[
			["alpha", 1, "70.8", 168],
			["beta", 2, "46.5", 168],
			["gamma", 3, "32.7", 168],
		],
	);
	for (const r of rows) {
		assert(r.low < r.score && r.high > r.score);
		assert(r.provisional && r.rank === null);
	}
});
test("orientation and non-scoring ballots", () => {
	const field = example();
	const expected = replay(field);
	field.votes = field.votes.map((v) => ({
		...v,
		a: v.b,
		b: v.a,
		left_id: v.right_id,
		right_id: v.left_id,
		choice: { A: "B", B: "A", tie: "tie" }[v.choice],
	}));
	field.votes.push({ ...field.votes[0], choice: "both-poor", n: 100 });
	assert.deepEqual(replay(field), expected);
});
test("shared places and disconnected groups", () => {
	const data = example();
	for (const v of data.votes) v.choice = "tie";
	assert(
		replay(data).every(
			(r) => r.score === 0.5 && r.position === 1 && r.rank === null,
		),
	);
	assert.equal(fit(3, [{ x: 0, y: 1, n: 5, points: 3 }], 1 / 1.5 ** 2), null);
});
test("missing planned slot, decided failure and render coverage", () => {
	const data = example();
	const first = data.slots[0];
	data.votes = data.votes.filter((v) => v.left_id !== first.attempt);
	const alpha = () => replay(data).find((r) => r.configuration === "alpha");
	assert.equal(alpha().reason, "renders");
	first.attempt = null;
	first.status = "pending";
	assert.equal(alpha().reason, "attempts");
	first.status = "failed";
	assert.equal(alpha().position, 1);
});
test("a collecting newcomer cannot supply the fortieth vote", () => {
	const field = example();
	field.cities = ["example"];
	field.tracks = ["threejs"];
	field.questions = ["realism"];
	field.slots = field.slots.filter((s) => s.track === "threejs");
	field.votes = field.votes.filter(
		(v) => v.track === "threejs" && v.question === "realism" && v.b === "beta",
	);
	const extra = field.slots.find((s) => s.configuration === "gamma");
	field.votes.push({
		...field.votes[0],
		b: "gamma",
		right_id: extra.attempt,
		n: 20,
	});
	assert(replay(field).every((r) => r.position === null));
	field.votes[0].n += 19;
	assert.deepEqual(
		replay(field).map((r) => r.position),
		[1, 2, null],
	);
});
