# RickshawBench scoring method 3

A provisional position describes how visitors rated a fixed set of reviewed rotations against the other eligible configurations in the selected field. A configuration identifies a model snapshot, agent version and settings. Even a position of 1 leaves the established rank empty.

## Run the synthetic example

Use Node 26 from the repository root. No installation, account, renderer or network is needed for these commands.

```sh
node scoring/v3/example.mjs
node --test scoring/v3/scoring.test.mjs
```

The example gives Alpha 70.8%, Beta 46.5% and Gamma 32.7%. Each configuration appears in 168 scoring comparisons. Each comparison contributes to two configurations. The score estimates expected points against a uniformly selected eligible opponent, so the three percentages need not sum to 100%.

[bradley-terry.ts](bradley-terry.ts) contains the website's method 3 estimator and admission logic. Its SHA-256 digest is `534bcd94a27482e1e0fcf6dac279478fbc06103b2c512c9dd5af3c65f44b5723`. [example.mjs](example.mjs) constructs synthetic inputs and calls that function. The package contains no guest data, production ballot exports, server code or anti-abuse rules.

## Preparing a replay

Use the method recorded on the snapshot. Methods 1 and 2 used direct comparisons. This package implements method 3 only. Record the scorer commit, snapshot ID, decision cutoff, eligible roster, prompt selection and included cities, tracks and questions. A score table alone cannot reconstruct the comparison network. Exact replay needs the matching aggregate inputs.

The caller supplies clean data to `replay`. Select independent-research results in scope first. The default combines compatible prompt versions. For a single-version filter, restrict both endpoints and the roster before aggregating. A filter may leave too little evidence. Use the same nonempty selection for every argument.

| Input | Meaning |
| --- | --- |
| rows | One summary per configuration with ID and snapshot as in the example. |
| slots | One record per planned attempt. Include configuration, city, track, master prompt version, status and a unique reviewed attempt ID or null. |
| votes | Accepted aggregate counts. Include city, track, question, configuration IDs a and b, matching attempt IDs left_id and right_id, choice and positive integer count n. Only compare distinct configurations in the same city and track. Exclude withdrawn endpoints, rejected records and duplicates. |
| cities, tracks, questions | Arrays of selected IDs. Track IDs are threejs and blender. The questions are realism and preference. Every combination forms a separate condition. |

For each configuration, city, track and included prompt version, require three decided slots and at least one reviewed qualifying render. A failed slot remains in the denominator of the failure rate, measured as failed divided by qualified plus failed. Pending, unavailable and interrupted attempts do not count as failures. No decided attempts means the rate is unavailable. A failed attempt receives no preference points and creates no comparison. Failure rate is reported separately.

## Admission and scoring

1. A win is one point, a loss zero and a tie half each. Both poor and skips supply no scoring evidence.
2. Require at least 40 scoring comparisons per configuration, at least five in every selected condition and one appearance of each qualifying render for each selected question. Remove ineligible configurations together. Recount against the remaining field until stable. Refit the entire field when a newcomer qualifies. Scores from different opponent fields are not directly comparable.
3. Require a connected comparison graph in every condition. A missing direct match can be estimated through common opponents. A disconnected condition withholds the combined positions.
4. Fit log strengths separately per condition. For configurations i and j, the expected point share is logistic(θᵢ − θⱼ). Maximize the binomial log likelihood using fractional tie points and subtract Σθᵢ² / (2 × 1.5²). The symmetric penalty keeps estimates finite. Average predicted point shares equally across opponents and then equally across conditions.
5. Sort by percentage rounded to one decimal place. Equal displayed scores share the same position, followed by the number of higher entries plus one. The field `used` counts scoring comparisons in the final fit. A collecting configuration has null score and position. All rows have `provisional: true` and `rank: null`.

## Reading uncertainty

For each condition, propagate the inverse penalized information matrix through the logit of the equal-opponent mean using the delta method. Transform the logit plus and minus 1.96 standard errors back to shares. Average the lower and upper endpoints separately across conditions.

These ranges are illustrative. They have no guaranteed 95% coverage across models, filters or repeated visits to the board. Repeated participation, audience changes and coordinated preferences can move the order without obvious warning. Three renders also limit generalization to future attempts. Neither non-overlapping ranges nor a high vote count establish a winner. Method 3 assigns no established rank range.
