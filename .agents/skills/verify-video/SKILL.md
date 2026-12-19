---
name: verify-video
description: "Drive and prove the video pipeline's user-facing surfaces the way the owner uses them: the Lavish review page (`python -m scripts.video revisar`) and vote pages, the recording kit and floating strip (faixa.html), the practice page (treino v3), the tldraw maps, and the CLI commands the owner or chief runs (`montar`, `conferir`, `entregar`, `gravar checar-tomada`). Playwright with real clicks, keys and audio, on private copies with their own ports and temp state, never the owner's live instances. Use when a change touches any of these and you must show it works, capture screenshots and transcripts, read a sent note back from the Lavish state.json, or re-check that a surface still behaves."
---

# Verify video

Read cold, mid-task. Everything here was run on this repo; if a command disagrees with reality, the repo wins: fix this file in the same PR.

This skill proves what the owner touches. What no user touches (a trava's maths, a filter) is proven by the code's own tests, mutants and a run on real data, not here.

## Surfaces

| Surface | The owner's instance (never drive) | What the skill drives instead | Feature file |
|---|---|---|---|
| Lavish review page and vote pages | chief's Lavish, port 4388 | its own Lavish on a free port with a temp state dir | [`features/review-page.md`](features/review-page.md), [`features/vote-pages.md`](features/vote-pages.md) |
| Recording kit and floating strip | 4398 (served at 8449) | `prototipo_kit.montar` into the run folder, served on a free port | [`features/kit-and-strip.md`](features/kit-and-strip.md) |
| Practice page, treino v3 | 4396 (served at 8446) | static page built into the run folder; only when the checkout has `prototipo_treino3` | [`features/practice-page.md`](features/practice-page.md) |
| tldraw maps | 8091 | a copy of the built page, served on a free port | [`features/tldraw-maps.md`](features/tldraw-maps.md) |
| CLI | none (no server) | each command on files in the run folder | [`features/video-cli.md`](features/video-cli.md) |

**Isolation rule.** Ports 4388, 4396, 4398, 8446, 8449 and 8091 belong to the owner. `scripts/jornada.py` keeps them in `VIVAS`: `verificar.py` never picks one, and `doctor` fails if a run holds one. Lavish gets `LAVISH_AXI_PORT` and `LAVISH_AXI_STATE_DIR` from the run, so `lavish-axi stop` stops only the run's server; never run `lavish-axi stop` without those variables. The review and vote journeys set `VIDEO_DADOS` to the run folder, so no file lands in `~/video-dados`.

## Launch

Python is the video venv (`/home/factory/video-venv/bin/python`, `VERIFY_VIDEO_PYTHON` overrides). Run from the repo root. The whole proof in one command (start, doctor, drive, cleanup, evidence kept):

```bash
/home/factory/video-venv/bin/python .agents/skills/verify-video/scripts/verificar.py provar <run-id> [journeys…]
```

The `cli` journey transcribes a real 29 s take and takes about 2 minutes; a tool timeout of 120 s kills it. Start long runs in the background (`setsid nohup … > run.out 2>&1 &`) and read the file.

Step by step:

```bash
… verificar.py subir <run-id> [--codigo <checkout>] [--treino-codigo <worktree with prototipo_treino3>]
… verificar.py doctor <run-id>
… verificar.py dirigir <run-id> [revisar voto kit mapa treino cli]
… verificar.py limpar <run-id>
```

`subir` builds the kit with `prototipo_kit.montar` under `systemd-run … MemoryMax=2G nice -n 19`, copies the built tldraw page (`VERIFY_VIDEO_MAPAS`, default `/tmp/protos-web/mapas-todas/tldraw`), and starts one static server per surface on a free port. Ready = `pronto: corrida <id> …` and the printed port map. Lavish is not started by `subir`: the first `lavish-axi` call of a journey starts it on the run's port. `--codigo` verifies another checkout (a PR worktree); `--treino-codigo` adds the practice page from a checkout that has it.

A run id is single use: `subir` refuses one whose folder exists (`/tmp/verify-video/<run-id>`, `VERIFY_VIDEO_RAIZ` overrides). Use a new id after a failure.

Heavy work (ffmpeg, Whisper, the kit build) runs one at a time under the 2 GB scope. Journeys run one after another; never start two runs at once.

## Doctor

`verificar.py doctor [<run-id>]`. Read-only. Without an id: venv, Playwright and numpy, Chromium, ffmpeg, npx, systemd-run and the tldraw page. With an id: every server pid is alive, no port is the owner's, each static port answers. Exit 0 prints `doctor: vale dirigir`; each `FALHOU` line names the fix. Run it first whenever anything looks off, and after any failed journey.

## Drive

`verificar.py dirigir <run-id> [journeys…]`: `revisar`, `voto`, `kit`, `mapa`, `treino`, `cli`. Each prints one `OK` or `FALHOU` line per check and ends with `RESULTADO: tudo certo`, `RESULTADO: FALHOU (n)` or `RESULTADO: PARCIAL: <journey> pulada (<why>)`; exit 0 only when nothing failed and nothing was skipped. A skipped journey (`treino` on `main`) is `PARCIAL` and exits 1 unless you pass `--permitir-pulada <journey>`; say in the PR body that it was not proven. **Read the feature file of the journey before driving, and read the screenshots after it passes.**

- Existing behavior: run the journey as written.
- New or changed behavior: add the check to the journey in `scripts/jornadas_*.py` and the line to its feature file. Locate by id, role or visible text read from the page source (`#enviar`, `#editor-texto`, `[data-voto-opcao]`, `#pequena`), never by position. Page text is English; read the exact string in the source.
- Exploration: `subir`, drive by hand with Playwright, then `limpar`. Leave no scratch journey behind.
- Never press Record in the practice page, never open the owner's practice or kit URLs, never send anything to the owner's Lavish.

## Evidence

Everything goes to `/tmp/verify-video/<run-id>/evidencias/`:

| File | What it is |
|---|---|
| `resultado.txt` | Every `OK`/`FALHOU` line and each `RESULTADO:` line |
| `<journey>/NN-<step>.png` | The page as the owner saw it at that step |
| `<journey>/NN-<step>.aria.yml` | Its accessibility tree |
| `<journey>/<command>.txt` | A CLI call: the command, its exit code, stdout, stderr |
| `<journey>/efeitos.json` | Values read outside the screen: audio decode counters, the Lavish URL, the prompts read back from `state.json`, localStorage |
| `revisar/feedback-guardado.md` | The `feedback-dono-…md` that `revisar --guardar` wrote |

Proof standards:

1. **Real user path.** Real clicks, real keys (`Space`, `N`, `O`, `+`, `D`, `Shift+1`), real mouse drags; the page is never driven by calling its internals. The one allowed shortcut: reading state (`R.notas`, `editor.getCurrentPageShapes()`) to verify, never to act.
2. **Action and resulting state.** A note is proven by the screenshot of the open note and the prompt in the run's `lavish-estado/state.json`, not by the button turning grey.
3. **Audio.** A page with sound is proven by the media counters (`webkitAudioDecodedByteCount > 0`, not paused, not muted, `currentTime` advancing) or by the Web Audio spy (`__som`: sources started, context `running`). That proves the page decodes and plays; it does not prove the owner's speakers.
4. **Side effects next to what is visible**: the file `--guardar` wrote, the `parte-1-v4.json` `nova-versao` wrote, the exit code of every CLI call.
5. **Mocks only at production boundaries.** Replaced here: the video (a synthetic 8 s clip with a sine tone), the owner's Lavish (a private one), the owner's state folders (a temp one). The CLI journey uses a real cut list and a real take read-only.
6. **Report what you did not prove**: see [`limites.md`](limites.md). Never report a surface as verified through a different entry point.

For the PR body, quote the command, the `RESULTADO:` lines and the evidence path. What only the owner's PC or Mac can show goes in the PR body as a `Prova que falta:` line.

## Cleanup

`verificar.py limpar <run-id>`: asks the run's Lavish to stop (only with the run's env), sends SIGTERM to the process groups it started (pids in `corrida.json`), removes `kit`, `mapa`, `treino`, `video-dados`, `lavish-estado` and `trabalho`, **keeps `evidencias/`** and prints how many files remain. Exit 1 if a server is still alive. `provar` always runs it, also after a failure. Never kill by process name; never `pkill` anything.

To discard the evidence too: `rm -rf /tmp/verify-video/<run-id>`.

## Branches

- **What is not proven, and why**: [`limites.md`](limites.md).
- **Changing `scripts/`**: run `python -I -m unittest discover -s .agents/skills/verify-video/scripts` (the helper's own tests: port choice, refusal of the owner's ports, cleanup keeps evidence), then one `provar`.
- **Keeping the map honest after the app changes**: `/home/factory/skills-do-mac/maintain-verification-skill/SKILL.md`. The generator that made this skill is `/home/factory/skills-do-mac/create-verification-skill/SKILL.md`.
