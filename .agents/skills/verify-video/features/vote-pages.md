# Vote pages

Pages that ask the owner for a vote (the contract is in `docs/pagina-de-voto.md`). The gate `python -m scripts.video.votar` must pass before a worker tells the chief; the owner then votes by clicking.

## Sub-features

- `voto-gate-accept` the gate accepts the three contract shapes (single vote, one item at a time with a result panel, audio).
- `voto-gate-refuse` the gate refuses a page that hides its summary.
- `voto-click` a real click-through votes every item and the summary lists each one.
- `voto-lavish` the same page works inside the run's Lavish iframe.

## How to get to it (user POV)

- A `.html` under `/tmp/protos-web` or `.lavish/`, opened by file path, by URL, or as a Lavish session.
- The test pages are `unico.html`, `quadro.html`, `audio.html` in scripts/video/dados_de_teste/votar (`roteiro.html` needs `--mapa`, `cego.html` needs `--gabarito`; neither is part of this journey).

## Driving it with Playwright (journey `voto`)

Preconditions: the three test pages exist in the checkout; a run with a Lavish port.

- **Gate accepts.** `python -m scripts.video.votar unico.html quadro.html audio.html`: exit 0, one `aprovado:` per page.
- **Gate refuses.** The journey writes `quebrada.html` (quadro.html plus CSS that hides the summary) and runs the gate: exit 1 with `o resumo para copiar não ficou visível`.
- **Click.** For `quadro.html` and `audio.html` opened by `file://`: click the first visible enabled `[data-voto-opcao]`, then `[data-voto-avancar]` or `[data-voto-concluir]` when visible, until no option is left. The journey FAILS unless the cards offered equal the items in `data-voto-itens`. `[data-voto-resumo]` is then visible and holds each item of `data-voto-itens`. Screenshots before and after.
- **In Lavish.** `npx -y lavish-axi quadro.html` with the run's env; open `/session/<id>`, find the frame that has `[data-voto-itens]`, repeat the click path.

## Gotchas

- `unico.html` posts to `/api/voto`; opened by `file://` the post fails and no summary appears. The gate intercepts the post; a click journey cannot. Do not click it by file.
- The gate never writes a real vote, and it votes in a fresh window with no stored vote.
- Never open the owner's vote sessions on 4388.
