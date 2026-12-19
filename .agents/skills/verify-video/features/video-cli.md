# Video CLI

The commands the owner or the chief types: `montar`, `conferir`, `entregar`, `gravar checar-tomada`. There is no page; the observable end state is the exit code, the printed lines and the files written.

## Sub-features

- `cli-montar` `montar <parte.json> nova-versao vK` copies a real cut list; it refuses to overwrite; `regras` without the prepared work refuses.
- `cli-conferir` `conferir <mp4> --so som` fails a quiet clip and passes a -14 LUFS clip.
- `cli-entregar` `entregar <mp4>` refuses without a review page and accepts with one.
- `cli-tomada` `gravar checar-tomada` transcribes a real take and prints one line per check.

## How to get to it (user POV)

- `python -m scripts.video <command> …` from the repo root (`docs/video/comandos.md`).

## Driving it with the shell (journey `cli`)

Preconditions: a real cut list at `/home/factory/video-dados/trava212/parte-1-v3.json` and a real take at `/home/factory/gravacoes/2026-12-13-14/2026-12-13_21-23/sf-v3 2026-12-13 21-23-22.mp4`, both read only (the cut list is copied). Heavy calls run under the 2 GB scope.

- **montar.** `montar --help`: exit 0. `montar partes/parte-1-v3.json nova-versao v4 --raiz <dir>`: exit 0 and `parte-1-v4.json` has `saida` `parte-1-v4.mp4`. The same call again: exit 1. `montar partes/parte-1-v4.json regras --raiz <dir>`: exit 1 (the prepared audio and words are missing).
- **conferir.** A 6 s clip at -30 LUFS: `conferir <mp4> --so som --sem-cache --relatorio <md>` exits 1 with `REPROVOU` and the measured LUFS. A clip loudnormed to -14 LUFS, stereo 48 kHz AAC 320k: exit 0 and two `passou`. A missing file: exit 2.
- **entregar.** `entregar <mp4> --raiz <dir>` before any page: exit 1, the message names `revisar`. After `revisar <mp4> --palavras … --pasta <dir>/.lavish/revisar-<name> --sem-abrir`: exit 0.
- **checar-tomada.** A missing file: exit 2. The real take with the repo's test roteiro and prosody map: exit 1, `REPROVADO`, one line each for `sincronia`, `transcricao` and the rest (about 2 minutes, 80 s of it Whisper).

## Gotchas

- `checar-tomada` prints `ainda não foi aprovado (voz --aprovar)` for the test prosody map and fails `tela` and `cobertura`: the test roteiro does not match the real take. The journey proves the command runs and reports; a passing take needs the real roteiro of the part.
- `--parte` writes to the registry and needs series and part number; the journey uses `--tomada 1` so nothing is registered.
- `montar tudo`, `preparar` and `final` are not driven (hours of video, Whisper); the repo's tests cover them (`scripts/video/montar/test_*.py`).
- A 12 s cut of the same take makes `checar-tomada` crash with `ZeroDivisionError` in `roteiro.trocas` (no words matched). It is outside this skill's scope; see the report.
