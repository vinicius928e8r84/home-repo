# Video verification map

The maintained source for verifying what the owner touches in the video pipeline. Read this index, then the feature file of the journey you drive.

## Baseline preconditions

- `scripts/verificar.py subir <run-id>` ran and `doctor <run-id>` printed `doctor: vale dirigir`.
- Every port, state folder and data folder belongs to the run. Never open 4388, 4396, 4398, 8446, 8449 or 8091.
- The browser is Playwright's headless Chromium with `--autoplay-policy=no-user-gesture-required`; a viewport is set per journey.
- Synthetic media (8 s clip with a 440 Hz tone, a 640x360 mp4) comes from ffmpeg inside the journey.

## Driving conventions

- Real keys and mouse; verify by reading state, never act through page internals.
- Evidence per step: a PNG, an accessibility tree, and `efeitos.json` for values outside the screen.
- A journey that cannot reach its surface reports the unmet precondition as `FALHOU`, or as `PULADA` with the checkout that would have it; it never passes through another entry point.

## Features

| Journey | File | Covers |
|---|---|---|
| `revisar` | [review-page.md](review-page.md) | `revisar` page in Lavish: play with audio, note, box, version swap, Send notes, `state.json`, `--guardar`, `entregar` |
| `voto` | [vote-pages.md](vote-pages.md) | the `votar` gate (accept and refuse) and real voting by click, plain and inside Lavish |
| `kit` | [kit-and-strip.md](kit-and-strip.md) | recording kit scenes and the floating strip `faixa.html` |
| `treino` | [practice-page.md](practice-page.md) | practice page v3: play, speed, loop, marks+ (only where the code exists) |
| `mapa` | [tldraw-maps.md](tldraw-maps.md) | the scene map in tldraw: open, draw, reload |
| `cli` | [video-cli.md](video-cli.md) | `montar`, `conferir`, `entregar`, `gravar checar-tomada` with exit codes |
