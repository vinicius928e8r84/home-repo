# Protótipo descartável: mapa do tldraw mais forte (cena 4 da parte 1)

Código de protótipo, feito para responder a uma pergunta do dono ("o mapa do tldraw perde a força perto do motion; dá para melhorar?"). Não é produção, não tem testes e não entra na main: fica só nesta branch, como fonte da decisão.

O que faz: desenha três variantes do mapa da cena 4 no tldraw de verdade (Chromium sem tela), monta cada uma no contexto real do vídeo (motion, mapa, motion, com o dono no canto), mede as travas propostas e grava a página de voto.

Um comando refaz tudo (uns 6 minutos; a primeira vez instala o tldraw na pasta de trabalho):

```
systemd-run --user --scope -q -p MemoryMax=2G nice -n 19 \
  /home/factory/video-venv/bin/python -m scripts.video.prototipo_mapa_v2.refazer /tmp/mapa-v2/refeito /tmp/protos-web/mapa-tldraw-v2
```

Depende do vídeo em `/home/factory/edicao-padrao/parte-1-v3.mp4` (só lê), de `ffmpeg`, `node` e do Playwright da venv de vídeo. Não escreve nada fora das duas pastas passadas.

| Arquivo | Papel |
|---|---|
| `variantes.py` | As três variantes como formas do tldraw (`.tldr`) e a lista de peças de cada uma |
| `tldraw_pagina.jsx`, `exportar.py` | Abrem o `.tldr` no tldraw sem tela e exportam um PNG por peça |
| `clipe.py` | Monta o clipe de contexto, quadro a quadro, com as entradas das peças nos tempos reais da fala |
| `medir.py` | Mede as travas propostas no desenho e no clipe (`medidas.json`) |
| `pagina.html`, `pagina.py` | A página de voto, com a tabela de travas preenchida pelas medidas |
| `confirmar.html`, `confirmar.py` | Segunda rodada: o padrão misto que o dono pediu (o mapa de hoje com o tamanho, as cores e as etiquetas da variante A, sem a barra lateral) e a página curta de confirmação, em inglês. Na terceira rodada as etiquetas ficaram arredondadas como as de hoje: contorno fechado do tldraw (forma `draw`) com o raio `RAIO` de `variantes.py`, medido no quadro por `confirmar.raio` |

Segunda rodada (uns 2 minutos; usa a mesma pasta de trabalho da primeira):

```
systemd-run --user --scope -q -p MemoryMax=2G nice -n 19 \
  /home/factory/video-venv/bin/python -m scripts.video.prototipo_mapa_v2.confirmar /tmp/mapa-v2/refeito /tmp/protos-web/mapa-tldraw-v2-misto
```
