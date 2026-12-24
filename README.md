# RickshawBench

How convincingly can an AI coding agent build a passenger auto-rickshaw that a local passenger would recognize?

[Website](https://rickshawbench.com) · [Evaluation protocol](protocol/policies/1.2.md) · [Three.js template](protocol/releases/1.3/threejs.txt) · [Blender template](protocol/releases/1.3/blender.txt) · [Release manifest](protocol/releases/1.3/index.json)

Prompt 1.2 removes agent-directed films. The benchmark renders a fixed 12-second rotation for inspection. Results retain their prompt version when compared across compatible pools.

Catalog 1.2 adds a second location under prompt and policy 1.1. See the [selection and source review](protocol/reviews/1.2.md). A catalog entry does not imply that results have been published.

The literal `{city}` placeholder is resolved from the city catalog when the task is delivered. Use `--city <slug>` to preview a resolved task. Only hashes of the resolved text are kept in the release manifest.

Each run begins with the same city brief and master instructions. The last paragraph assigns the tools. Agents research real vehicles independently, build their own geometry and submit an editable scene and documentation. Each model and agent pairing has three independent attempts per city and track. Failed attempts stay in the record.

| Track | Vehicle | Final capture |
| --- | --- | --- |
| Three.js | Procedural geometry in JavaScript | Three.js with GPU acceleration |
| Three.js + Blender | Packed Blender project exported to GLB | Three.js with GPU acceleration |

The [orbit controller](runner/orbit.mjs) supplies the camera, plain background, lighting and floor for prompt 1.2. The harness stores its own inspection recording. The agent provides no video.

Historical [prompt 1.1](protocol/releases/1.2) uses a plain light gray background. Agents choose lighting, the optional unmarked floor finish, framing, movement and cuts. The [studio](runner/studio.js) checks the background and scene hierarchy. Human review still matters for authenticity, scenery hidden in the geometry, rights and anonymity. The historical [1.0 prompts](protocol/releases/1.0) remain available for comparison.

## Provisional leaderboard

[Scoring method 3](scoring/v3/README.md) includes the Bradley–Terry scorer, an offline example and tests. Within a [voting season](scoring/v3/README.md#voting-seasons), new ballots use each configuration’s latest fully reviewed batch. Accepted votes on earlier compatible builds still count. A major prompt change starts a fresh season. Scoring versions are independent of the prompt and catalog versions.

## Verify the inputs

Use Python 3.11 or later and uv. These commands exercise synthetic records and print the exact task text. They make no model calls.

```sh
uv sync --frozen
uv run --frozen python -m benchmark check
uv run --frozen python -m unittest
uv run --frozen python -m benchmark prompt --release 1.3 --track threejs
uv run --frozen python -m benchmark prompt --release 1.3 --track blender
```

[Prompt assembly](benchmark/revisions.py) checks the archived text byte for byte. [Attempt validation](benchmark/attempts.py) checks provenance, time limits, required files and usage. [Film validation](benchmark/film.py) checks every decoded frame and presentation timestamp. For prompt 1.2 the inspection recording has one silent H.264 video stream at 960 × 540 and 288 frames at 24 fps. Each camera pose must match orbit-1. Earlier releases retain their original validation. Missing token counts remain unknown.

## Rehearse both tracks

Use Node 26, Docker and a dedicated test machine. The Metal rehearsal requires an Apple silicon Mac with Google Chrome installed under Applications. Run the synthetic tests only on reviewed code. The images run Blender, FFmpeg and the software reference checks in disposable containers. The GPU path streams frames from a clean, offline Chromium sandbox to a networkless encoder. A software GPU fails the hardware check.

```sh
npm ci --ignore-scripts
sh runner/build.sh
RB_DOCKER_TESTS=1 uv run --frozen python -m unittest tests.test_runner_docker
RB_GPU_TESTS=1 uv run --frozen python -m unittest tests.test_rotation
```

Record the exact git commit, browser build, GPU and image digests for a cohort. Chrome updates and rebuilt container images may change results. Reproducing the checks does not guarantee bit-identical pixels across different machines. Keep hardware and software constant within a cohort.

## What is here

The [runner](benchmark/runner.py), [research broker](benchmark/research.py), [tool interface](benchmark/pilot_tools.py), [GPU capture](benchmark/gpu.py), [Blender export](runner/tools/export.py), [fixtures](runner/fixture) and [record schema](protocol/schema/attempt-v1.json) are public. The [versioning guide](protocol/README.md) explains how future challenges retain their earlier inputs.

The fixtures are synthetic test data. They are never eligible for rankings. Account sign-in, scheduling, unpublished artifacts and moderation stay outside this repository. A mechanical pass alone does not publish an attempt or give it a score.

## License

The [MIT License](LICENSE) covers the original code, prompts, protocol, documentation and synthetic fixtures in this repository. Retain the copyright and license notice when redistributing them.

Third-party dependencies keep their own licenses. This grant excludes the private website, research imagery, generated submissions and benchmark videos. Check each published submission’s rights information before reuse.

## Publication checks

Run `npm ci --ignore-scripts`, `node --test tests/metrics.mjs` and `uv run --frozen python -m unittest`. The opt-in GPU fixtures require the pinned offline images, Chrome and Apple Metal. Enable them with `RB_GPU_TESTS=1`. No provider is contacted.

The functions in `benchmark.review` inspect an original film in its networkless image, verify source archive paths and scan for credential patterns before measuring a reviewed scene. A scan is only a first pass. An operator must check asset provenance, rights and uncertain cases. A failed or inconclusive export stays out of downloads pending review. These checks do not change the original qualification.

**Measurement version 1.** The orbit-1 studio renders at 960 × 540 with the recorded GPU, browser and Three.js versions. Visible geometry counts submitted triangle ranges by group, respecting indices and instances. Vertex counts include all position entries for every visible instance. Studio counts include the floor. Renderer draw counts include actual passes. Vehicle draws use the same camera with the floor hidden. Eight warmups precede 32 evenly spaced views. Frame time includes camera updates, rendering and a synchronous one-pixel readback. The report gives nearest-rank p10, median and p90. This measures a particular device and driver under local load. Never pool timings across environments or use them for scoring.

The portable file is the original Blender GLB or a binary Three.js export of the procedural vehicle. Both pass through the same reload and inspection path. Compare visible instances, triangles, material counts, bounding box drift (15 mm tolerance) and framing at 32 angles. Flag mean absolute RGB differences above 2.5% of the full scale at any of four views at 240 × 135. GLB viewers may handle lighting, textures and shaders differently. A passing comparison does not imply pixel identity.

### Blender export validation

One Blender mesh object can produce several Three.js meshes when materials
split it into primitives. The GPU studio checks object counts against nodes
in the selected glTF scene, verifies the loaded primitives, then checks the
vehicle after the build hook. Material and bounds checks still apply.
This correction changes validation only. The prompt, capture preset and
time budget stay the same. Archived attempts retain their original commit.
Run `node --test tests/export-guard.test.mjs scoring/v3/scoring.test.mjs`
after installing the locked npm dependencies to exercise both studios and
the eligibility examples offline.
