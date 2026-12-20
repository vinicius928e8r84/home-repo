# Recording kit and floating strip

The page the owner reads on recording day (`index.html`, scenes 9 to 12, three passes) and the strip (`faixa.html`) that floats under the camera with the lines, the marks and a scrolling pace.

## Sub-features

- `kit-scenes` the scene tabs show each scene's points.
- `kit-quadros` a scene with map stills shows them one by one (`Alt+→` next, `Alt+←` back, or the buttons); scenes 2 to 8 of part 2 exist only as these stills.
- `kit-links` the kit links to the practice page and the maps; the links are read, never followed.
- `faixa-open` the launcher opens the strip (`Open the floating strip`, or `Without it: plain small window`).
- `faixa-run` `Space` counts 5 s, then the lines scroll at the pace; `+` and `-` change it.
- `faixa-modes` `1` `2` `3` switch the pass; `marks+`, `A+`, `dark` change look; the choice stays in localStorage.

## How to get to it (user POV)

- `http://<host>:8449/` is the kit; `faixa.html` beside it. The strip's real window is a Document Picture-in-Picture (https and Chrome or Edge only).
- The run serves the same files from `prototipo_kit.montar --saida <run>/kit` on a free port.

## Driving it with Playwright (journey `kit`)

Preconditions: `subir` built the kit (`montar-kit.txt` shows `kit em …`).

- **Scenes.** Open `/index.html`; body contains `Run the skill`. Click the text `Scene 11`; body contains `Test coverage`.
- **Stills.** Click `[data-aba="5"]`; `#quadro-n` reads `Step 1 of 29`. Press `Alt+ArrowRight` three times: `#quadro-n` reads `Step 4 of 29` and `#quadro` is `quadros/cena-05/04.png`, 1920 px wide.
- **Links.** The link `Open the practice page` has an `href` with port `8446`; read the attribute, do not click it.
- **Launcher.** Open `/faixa.html`, click `#pequena`; a popup 720x200 opens at `faixa.html?cena=9&janela=1`.
- **Run.** In the popup press `Space`: `#contagem` reads `4` or `3`. Wait 5.5 s: `#estado` no longer starts with `0:00`. Press `+`: `#ppm` changes. Press `2`, click `#prosodia`, `#letra-mais`, `#fundo`; screenshots; `localStorage` is not empty.
- **Sentence fits.** At 1920x1080 the first `.frase` is one row and not clipped by `.janela`; at 720x200 it is not clipped. FAILS otherwise.

## Gotchas

- The real strip needs `documentPictureInPicture`; headless Chromium over http has none, so the plain small window (`#pequena`) stands in. The floating behaviour is not proven here (see `limites.md`).
- The stills come from `render.py --quadros` of the Astra copy (`prototipo_kit.montar --quadros`, default `/home/factory/video-dados/mapas-estilo-astra/p2/quadros`). Without that folder the kit has no stills and the stills check fails.
- The kit is static; `montar` reads the treino v2 `dados.json` and the maps in `/tmp/protos-web/mapas-todas/record`. If they are missing the build fails and `subir` stops with the log path.
