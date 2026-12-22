# Benchmark records

The reviewed templates are in [Three.js only](releases/1.1/threejs.txt) and [Three.js + Blender](releases/1.1/blender.txt). The [evaluation protocol](policies/1.1.md) covers research, attempts and qualification. The [machine-readable limits](policies/1.1.json) belong to the same policy revision.

The catalog supplies the city and country. The same `{city}` template serves every city. The first paragraph and complete task hashes are computed after substitution in memory. In the 1.0 and 1.1 manifests, city-specific text keys refer to those digests, not stored prompt files.

## Revisions

1. Draft new component files under prompts or policies. An unpublished draft can change and has no voting pool. The first paragraph is the city brief, followed by the shared master and exactly one tool paragraph. Preserve UTF-8, LF line endings and a single final newline. The assembly adds one blank line between components.
2. Review exact text diffs, source evidence, coverage and tool changes before publication. A release specification records the chosen component IDs, policy ID, UTC timestamp and change note. Use a new revision ID for each changed component. Keep draft files separate from the public index.
3. Call benchmark.revisions.publish with the approved specification. It writes one new local directory, refusing overwrites, containing generic templates and input and output digests. A repository snapshot is independent of website deployment and job execution. Verify every release before integration. Reject any edit or deletion of previously released files, including changes to their pinned inputs.
4. Supersede by creating another release. Even a correction to task text gets a new ID and a change note. Correct descriptive errors separately in the changelog. If a revision must be withdrawn, preserve the reason, historical IDs and safe metadata. Never move votes or edit old attempts.
5. For each publication, compare the previous and current indexes with benchmark.revisions.plan. Shared master, tool or policy changes refresh both tracks for every active city. A local change refreshes only that city in both tracks. Retired cities keep historical records. A newly registered configuration receives its own initial plan. Queueing and agent execution are separate operations.

A release is a catalog snapshot. Identify a comparison pool by city, brief, master, both tool revisions, policy and voting question, then by track. Preserve unchanged cities' original slots and results across catalog releases. Link historical reports to the original snapshot, exact prompt, ratings version and dated ballot set. Use unavailable markers for missing configurations. Keep past standings reachable when a newer pool has too little evidence.

## Attempt records

[JSON Schema](schema/attempt-v1.json) describes a public terminal record. The Python validator also checks release provenance, event order, elapsed time, token semantics and track evidence. The SQLite reference store accepts identical replays, rejects conflicting IDs and preserves replacement history. Later storage adapters must enforce the same invariants and authorize the configuration and slot against the queue.

The six fixtures are synthetic records for contract tests, with synthetic file digests. They are never benchmark submissions. Each track includes a qualified, failed and interrupted example. The fixtures do not certify a working renderer. The qualification service must verify files and tool evidence before issuing real records.
