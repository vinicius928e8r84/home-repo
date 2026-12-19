# Practice page (treino v3)

The page where the owner shadows the model voice sentence by sentence before recording: ladder (groups, sentence, paragraph, scene, free), loop, speed, marks.

## Sub-features

- `treino-play` Play schedules the model audio.
- `treino-speed-marks-loop` `S`, `M`, `L` change speed, marks+ and loop; settings stay in localStorage (`treino-v3`).
- `treino-record` Record, transcribe and compare with the text (needs the server).

## How to get to it (user POV)

- `https://<host>:8446/` (server on 4396). The code lives in scripts/video/prototipo_treino3 (a folder), which is on branch `pi/treino3` and not on `main`.

## Driving it with Playwright (journey `treino`)

Preconditions: `subir <run> --treino-codigo <checkout with prototipo_treino3>` (it builds the page with `--sem-rede` from the cached voice in `~/video-dados/treino-v3/voz`). Without the flag the journey prints `PULADA` and passes: the surface does not exist in the checkout.

- **Open.** `/index.html`; the scene tabs in `#abas` exist.
- **Scene.** Click the tab `Scene 10`.
- **Play.** Click `#tocar`; after 2.5 s the Web Audio spy shows sources started and a context in state `running` with `currentTime` > 1.
- **Settings.** Press `Space` (stop), `s` (speed 0.8), `m` (marks+), `l` (loop), `ArrowRight`. `localStorage['treino-v3']` holds `vel` 0.8 and `prosodia` true.

## Gotchas

- Web Audio has no counters like a media element; the journey wraps `AudioBufferSourceNode.start` before the page loads.
- `treino-record` is not driven: the server loads Whisper (about 3.5 GB, above the 2 GB scope) and needs a microphone.
- The voice files come from edge-tts; `--sem-rede` fails if the voice was never cached on this machine.
