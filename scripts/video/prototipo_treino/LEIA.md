# Treino de fala v2: protótipo descartável

Três variantes de layout da mesma página de treino, para o dono escolher uma. Nada aqui é código de produção: a variante que ganhar é reescrita no lugar certo e esta pasta sai da branch principal.

## Rodar

```
nice -n 19 /home/factory/video-venv/bin/python -m scripts.video.prototipo_treino.preparar
nice -n 19 /home/factory/video-venv/bin/python -m scripts.video.prototipo_treino.servidor 4396
```

O primeiro comando sintetiza a voz modelo de cada frase (edge-tts, com cache em `voz/`), mede cada uma (Praat) e grava `dados.json`. O segundo serve a página em `http://127.0.0.1:4396/`. As variantes trocam em `?variant=a`, `b` ou `c`, pela barra flutuante embaixo ou pelas teclas 1, 2 e 3. A página de voto fica em `/voto`.

Os dados ficam fora do repo, em `~/video-dados/treino-v2/` (ou na pasta da variável `TREINO_V2_PASTA`): `antiga/` (cópia da página antiga, de onde vêm os textos), `voz/`, `fontes/`, `gravacoes/`, `capturas/`, `tentativas.jsonl` e `votos.jsonl`.

## O que cada tentativa mede

Tudo local, sem modelo de linguagem. O faster-whisper (o mesmo modelo e as mesmas opções de `scripts/video/transcricao.py`) ouve a gravação sem saber o texto; o Praat mede tom e energia; `scripts/video/prosodia.py` dá as notas com os limiares de `prosodia-limiares.json`. A referência é a voz modelo medida pelo mesmo caminho. Cada número da página traz ao lado como foi medido.

## O erro de ouvir frase por frase

Na página antiga o servidor não atendia pedido de pedaço (`Range`), então o navegador não conseguia saltar dentro do áudio do ponto e tocava tudo desde o começo. Aqui o servidor atende `Range`, cada frase tem o próprio arquivo e o trecho toca pelo Web Audio, que não depende de salto. A prova é `e2e/ouvir.mjs`:

```
PLAYWRIGHT_CORE=<pasta do playwright-core> CHROMIUM=<binário do Chromium> node scripts/video/prototipo_treino/e2e/ouvir.mjs http://127.0.0.1:4396 <gravação.wav>
```
