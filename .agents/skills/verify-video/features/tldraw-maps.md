# tldraw maps

The scene map the owner sees while recording (`?tudo=1&foco=1` opens the whole map without menus). It is tldraw: the owner can draw on it live, and the drawings persist.

## Sub-features

- `mapa-open` the scene opens with its title, subtitle and pieces.
- `mapa-draw` `D` and a mouse drag add a stroke.
- `mapa-keys` `Shift+1` fits the frame; `Alt+→` and `Alt+←` change scene.
- `mapa-persist` strokes survive a reload; `&reset=1` clears them.

## How to get to it (user POV)

- `http://<host>:8091/mapas-todas/tldraw/index.html?tudo=1&foco=1` (the kit's `mapa` link adds those parameters).
- The run serves a copy of the built page (`index.html`, `app.js`, `mapa.json`, `assets/`) from `VERIFY_VIDEO_MAPAS`.

## Driving it with Playwright (journey `mapa`)

Preconditions: the copied page answers on the run's `mapa` port.

- **Open.** Load `/index.html?tudo=1&foco=1&reset=1`, wait for `window.tldrawReady`; body contains `Test coverage`.
- **Draw.** Press `d`, drag from (300,500) through (500,560) to (700,500), press `Escape`: `editor.getCurrentPageShapes().length` grows by 1.
- **Keys.** `Shift+1`, `Alt+ArrowRight`, `Alt+ArrowLeft`; screenshots.
- **Persist.** Reload without `reset=1`: the shape count equals the count after drawing.

## Gotchas

- The page is built by the chief's tooling from pagina.jsx in scripts/video/mapa/tldraw into `/tmp/protos-web/mapas-todas/tldraw`; the skill copies the build, it does not rebuild it. A change to `pagina.jsx` needs a new build before this journey proves it.
- The tldraw licence watermark appears on screen (bottom right); exported frames do not have it.
- The persistence key is shared by origin; the run's port gives it its own storage, so the owner's drawings are never touched.
