// Synthetic, prefiltered aggregate evidence. No network access or real ballots.
import { pathToFileURL } from "node:url";
import { provisional } from "./bradley-terry.ts";

export function example() {
	const cities = ["example"];
	const tracks = ["threejs", "blender"];
	const questions = ["realism", "preference"];
	const rows = ["alpha", "beta", "gamma"].map((configuration) => ({
		configuration,
		snapshot: configuration,
		score: null,
		low: null,
		high: null,
		provisional: true,
		rank: null,
	}));
	const slots = [],
		votes = [];
	for (const city of cities)
		for (const track of tracks) {
			const id = (model, i) => [city, track, model, i].join("-");
			for (const { configuration } of rows)
				for (let i = 1; i <= 3; i++)
					slots.push({
						configuration,
						city,
						track,
						master: "1.2",
						status: "eligible",
						attempt: id(configuration, i),
					});
			for (const question of questions) {
				for (const [a, b, wins, losses, ties] of [
					["alpha", "beta", 4, 2, 1],
					["alpha", "gamma", 5, 1, 1],
					["beta", "gamma", 3, 2, 2],
				]) {
					for (let i = 1; i <= 3; i++)
						for (const [choice, n] of [
							["A", wins],
							["B", losses],
							["tie", ties],
						])
							votes.push({
								city,
								track,
								question,
								a,
								b,
								left_id: id(a, i),
								right_id: id(b, i),
								choice,
								n,
							});
				}
			}
		}
	return { rows, slots, votes, cities, tracks, questions };
}
export function replay({ rows, slots, votes, cities, tracks, questions }) {
	return provisional(rows, slots, votes, cities, tracks, questions);
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url)
	console.log(JSON.stringify(replay(example()), null, 2));
