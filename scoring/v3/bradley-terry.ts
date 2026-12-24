type Pair = { x: number; y: number; n: number; points: number };
const logistic = (x: number) => 1 / (1 + Math.exp(-x));
// Solve H delta = gradient by Gaussian elimination. The L2 penalty makes H
// positive definite, including in slices with a player who has never lost.
function solve(h: number[][], g: number[]) {
	for (let j = 0; j < g.length; j++) {
		for (let i = j + 1; i < g.length; i++) {
			const factor = h[i][j] / h[j][j];
			for (let k = j + 1; k < g.length; k++) h[i][k] -= factor * h[j][k];
			g[i] -= factor * g[j];
		}
	}
	for (let i = g.length - 1; i >= 0; i--) {
		for (let k = i + 1; k < g.length; k++) g[i] -= h[i][k] * g[k];
		g[i] /= h[i][i];
	}
	return g;
}

export function fit(
	size: number,
	pairs: Pair[],
	penalty: number,
	ranges = false,
) {
	const theta = Array(size).fill(0);
	// Refuse to compare disconnected groups even though the prior could anchor them.
	const seen = new Set([0]);
	for (const i of seen)
		for (const { x, y } of pairs) {
			if (x === i) seen.add(y);
			if (y === i) seen.add(x);
		}
	if (seen.size !== size) return null;
	for (let step = 0; step < 80; step++) {
		const g = theta.map((v) => -penalty * v);
		const h = theta.map((_, i) => theta.map((_, j) => (i === j ? penalty : 0)));
		for (const { x, y, points, n } of pairs) {
			const p = logistic(theta[x] - theta[y]);
			const residual = points - n * p;
			const information = n * p * (1 - p);
			g[x] += residual;
			g[y] -= residual;
			h[x][x] += information;
			h[y][y] += information;
			h[x][y] -= information;
			h[y][x] -= information;
		}
		const delta = solve(ranges ? h.map((row) => row.slice()) : h, g);
		const norm = Math.max(...delta.map(Math.abs));
		if (norm < 1e-9) return { theta, information: ranges ? h : [] };
		for (let i = 0; i < size; i++) theta[i] += delta[i] / Math.max(1, norm);
	}
	throw Error("Fit failed to converge");
}

// Pointwise approximation for the displayed renders in a single condition.
// Propagate the full inverse penalized Hessian through the logit of the
// equal-opponent mean. Transform back to keep even unanimous results bounded.
function range(theta: number[], information: number[][], i: number) {
	const gradient = theta.map(() => 0);
	let score = 0;
	for (let j = 0; j < theta.length; j++) {
		if (j === i) continue;
		const p = logistic(theta[i] - theta[j]);
		const d = (p * (1 - p)) / (theta.length - 1);
		score += p / (theta.length - 1);
		gradient[i] += d;
		gradient[j] -= d;
	}
	const scale = score * (1 - score);
	if (!(scale > 0)) throw Error("Invalid fitted share");
	const slope = gradient.map((x) => x / scale);
	const covariance = solve(
		information.map((row) => row.slice()),
		slope.slice(),
	);
	const width =
		1.96 *
		Math.sqrt(
			Math.max(
				0,
				covariance.reduce((sum, c, j) => sum + c * slope[j], 0),
			),
		);
	const logit = Math.log(score / (1 - score));
	return { score, low: logistic(logit - width), high: logistic(logit + width) };
}
export const admission = { votes: 40, perCondition: 5, attempts: 3 };
type Entry = {
	configuration: string;
	city: string;
	track: string;
	master?: string;
	attempt: string | null;
	status: string;
};
type Vote = {
	city: string;
	track: string;
	question: string;
	a: string;
	b: string;
	left_id: string;
	right_id: string;
	choice: string;
	n: number;
};
type Summary = {
	configuration: string;
	score: number | null;
	low: number | null;
	high: number | null;
	provisional: boolean;
	rank: number | null;
	snapshot: string;
};
type Reason =
	"attempts" | "votes" | "coverage" | "renders" | "opponents" | "disconnected";
const key = (...v: string[]) => JSON.stringify(v);
export function provisional<T extends Summary>(
	rows: T[],
	slots: Entry[],
	votes: Vote[],
	cities: string[],
	tracks: string[],
	questions: string[],
) {
	const conditions = cities.flatMap((city) =>
		tracks.flatMap((track) =>
			questions.map((question) => ({
				city,
				track,
				question,
				id: key(city, track, question),
			})),
		),
	);
	const reasons = new Map<string, Reason>();
	// Freeze evidence at the pass where each model left the field. A later
	// pass can be empty, which would otherwise hide the actual shortfall.
	const checks = new Map<
		string,
		{
			votes: number;
			opponents: number;
			groups: {
				city: string;
				track: string;
				question: string;
				votes: number;
				unseen: number;
			}[];
		}
	>();
	const completed = new Map<string, Entry[]>();
	for (const { configuration: id } of rows) {
		const entries = slots.filter((s) => s.configuration === id);
		const versions = new Set(entries.map((s) => s.master));
		// Every version in scope has its own three planned attempts.
		for (const city of cities)
			for (const track of tracks)
				for (const master of versions) {
					const part = entries.filter(
						(s) => s.city === city && s.track === track && s.master === master,
					);
					if (
						part.length !== admission.attempts ||
						!part.some((s) => s.attempt) ||
						part.some(
							(s) =>
								s.status === "unavailable" ||
								(!s.attempt && s.status !== "failed"),
						)
					)
						reasons.set(id, "attempts");
				}
		completed.set(
			id,
			entries.filter((s) => s.attempt),
		);
	}
	const scoring = votes.filter((v) => ["A", "B", "tie"].includes(v.choice));
	// Drop incomplete configurations together and repeat until no participant
	// needs votes against an unranked model to meet the admission rule.
	let models = rows
		.map((r) => r.configuration)
		.filter((id) => !reasons.has(id))
		.sort();
	let counted: Vote[] = [];
	while (models.length) {
		const included = new Set(models);
		counted = scoring.filter((v) => included.has(v.a) && included.has(v.b));
		for (const id of models) {
			const counts = new Map<string, number>(),
				seen = new Set<string>();
			let total = 0;
			for (const v of counted) {
				if (v.a !== id && v.b !== id) continue;
				const k = key(v.city, v.track, v.question);
				counts.set(k, (counts.get(k) ?? 0) + v.n);
				seen.add(key(v.a === id ? v.left_id : v.right_id, v.question));
				total += v.n;
			}
			const groups = conditions.map(({ city, track, question, id: group }) => ({
				city,
				track,
				question,
				votes: counts.get(group) ?? 0,
				unseen: (completed.get(id) ?? []).filter(
					(slot) =>
						slot.city === city &&
						slot.track === track &&
						!seen.has(key(slot.attempt as string, question)),
				).length,
			}));
			checks.set(id, { votes: total, opponents: models.length - 1, groups });
			if (total < admission.votes)
				reasons.set(id, models.length === 1 ? "opponents" : "votes");
			else if (
				conditions.some((c) => (counts.get(c.id) ?? 0) < admission.perCondition)
			)
				reasons.set(id, "coverage");
			else if (
				completed
					.get(id)
					?.some((s) =>
						questions.some((q) => !seen.has(key(s.attempt as string, q))),
					)
			)
				reasons.set(id, "renders");
		}
		const next = models.filter((id) => !reasons.has(id));
		if (next.length === models.length) break;
		models = next;
	}
	const index = new Map(models.map((id, i) => [id, i]));
	const estimates = models.map(() => ({ score: 0, low: 0, high: 0, used: 0 }));
	if (models.length >= 2)
		for (const c of conditions) {
			// Collapse render pairs and both display orientations to one edge.
			const edges = new Map<string, Pair>();
			for (const v of counted) {
				if (
					v.city !== c.city ||
					v.track !== c.track ||
					v.question !== c.question
				)
					continue;
				const a = index.get(v.a),
					b = index.get(v.b);
				if (a === undefined || b === undefined) continue;
				const x = Math.min(a, b),
					y = Math.max(a, b),
					k = `${x}-${y}`;
				const edge = edges.get(k) ?? { x, y, n: 0, points: 0 };
				edge.n += v.n;
				edge.points +=
					v.n *
					(v.choice === "tie" ? 0.5 : Number((a === x) === (v.choice === "A")));
				edges.set(k, edge);
				estimates[x].used += v.n;
				estimates[y].used += v.n;
			}
			const fitCell = fit(
				models.length,
				[...edges.values()].sort((a, b) => a.x - b.x || a.y - b.y),
				1 / 1.5 ** 2,
				true,
			);
			if (!fitCell) {
				for (const id of models) reasons.set(id, "disconnected");
				break;
			}
			for (const [i, e] of estimates.entries()) {
				const cell = range(fitCell.theta, fitCell.information, i);
				for (const k of ["score", "low", "high"] as const)
					e[k] += cell[k] / conditions.length;
			}
		}
	// Keep the established rank channel empty. Neither compatibility filters
	// nor a large count may turn this preview into a claim of a winner.
	const result = rows.map((row) => {
		const i = index.get(row.configuration);
		const e =
			i === undefined || reasons.has(row.configuration) ? null : estimates[i];
		return {
			...row,
			rank: null,
			provisional: true,
			position: null as number | null,
			reason: reasons.get(row.configuration) ?? null,
			eligibility: checks.get(row.configuration) ?? null,
			score: e?.score ?? null,
			low: e?.low ?? null,
			high: e?.high ?? null,
			used: e?.used ?? 0,
		};
	});
	const display = (value: number | null) =>
		value === null ? -1 : Number((value * 100).toFixed(1));
	result.sort(
		(a, b) =>
			display(b.score) - display(a.score) ||
			a.snapshot.localeCompare(b.snapshot) ||
			a.configuration.localeCompare(b.configuration),
	);
	for (const row of result)
		if (row.score !== null)
			row.position =
				1 + result.filter((r) => display(r.score) > display(row.score)).length;
	return result;
}
