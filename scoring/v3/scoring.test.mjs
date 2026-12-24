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

test("report the pass that blocked a rating, including cascading exclusions", () => {
	const field = example();
	field.tracks = ["threejs"];
	field.questions = ["realism"];
	field.rows = ["a", "b", "c", "d", "e"].map((configuration) => ({
		...field.rows[0],
		configuration,
		snapshot: configuration,
	}));
	field.slots = field.rows.flatMap(({ configuration }) =>
		[1, 2, 3].map((i) => ({
			...field.slots[0],
			configuration,
			attempt: configuration + i,
		})),
	);
	field.votes = [];
	for (const [a, b, count] of [
		["a", "b", 17],
		["a", "c", 18],
		["b", "c", 17],
		["a", "d", 8],
		["a", "e", 8],
		["b", "d", 7],
		["b", "e", 8],
		["c", "d", 9],
		["c", "e", 7],
		["d", "e", 8],
	]) {
		for (let i = 1; i <= 3; i++)
			field.votes.push({
				city: "example",
				track: "threejs",
				question: "realism",
				a,
				b,
				left_id: a + i,
				right_id: b + i,
				n: i === 3 ? count - 2 : 1,
				choice: "tie",
			});
	}
	const rows = replay(field);
	assert.deepEqual(
		rows.map((r) => r.eligibility.votes),
		[35, 34, 35, 32, 31],
	);
	assert.deepEqual(
		rows.map((r) => r.eligibility.opponents),
		[2, 2, 2, 4, 4],
	);
	for (const r of rows) {
		assert.equal(r.reason, "votes");
		assert.equal(r.score, null);
		assert.equal(r.eligibility.groups[0].votes, r.eligibility.votes);
	}
	for (const i of [0, 3, 6]) field.votes[i].n += 3;
	const ready = replay(field);
	assert.equal(ready.filter((r) => r.position).length, 3);
	for (const r of ready.filter((r) => r.position))
		assert.equal(r.eligibility.votes, r.used);
});
