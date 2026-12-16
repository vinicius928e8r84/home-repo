# Treino de fala v2: protótipo descartável

A página de treino de fala no layout "Pauta", que o dono escolheu entre três em 16/12. Nada aqui é código de produção: o que ficar é reescrito no lugar certo e esta pasta sai da branch principal.

## Rodar

```
nice -n 19 /home/factory/video-venv/bin/python -m scripts.video.prototipo_treino.preparar
nice -n 19 /home/factory/video-venv/bin/python -m scripts.video.prototipo_treino.servidor 4396
```

O primeiro comando sintetiza a voz modelo de cada frase das cenas 9 a 12 (edge-tts, com cache em `voz/`), mede cada uma (Praat) e grava `dados.json`. O segundo serve a página em `http://127.0.0.1:4396/`. O endereço guarda onde se está: `?f=c9-p1-f1` abre a frase e `&e=ponto` abre o ponto inteiro.

Os dados ficam fora do repo, em `~/video-dados/treino-v2/` (ou na pasta da variável `TREINO_V2_PASTA`): `antiga/` (cópia da página antiga, de onde vêm os textos), `voz/`, `fontes/`, `gravacoes/` e `tentativas.jsonl`.

## Frase, ponto e trecho

Cada cena tem pontos e cada ponto tem frases. A página trabalha em três tamanhos: o ponto inteiro (tecla T), uma frase, e um trecho de uma a três palavras (clique ou arraste). Em qualquer um deles dá para ouvir o modelo (Enter), a gravação (V), um depois do outro (D) e os dois juntos (S), e gravar (espaço).

A gravação do ponto inteiro é uma só. O servidor ouve a gravação uma vez e separa as palavras por frase pelo alinhamento com o texto (`comparar.fatias`); as medidas saem por frase. Ouvir uma frase ou um trecho depois de gravar o ponto toca o pedaço correspondente da mesma gravação.

## Os dois juntos e onde muda

No modo "os dois juntos" as duas vozes tocam ao mesmo tempo pelo Web Audio, alinhadas pelo começo da primeira palavra ouvida (no ponto inteiro, frase a frase). Cada voz tem o seu volume e há a opção de um em cada ouvido. Um cursor de cada voz anda sobre a curva e sobre as palavras.

As marcas de divergência saem de `divergencia.py`, por código, palavra por palavra, com os limiares de `prosodia-limiares.json`: tom (cada voz contra a própria média; `faixa_de_tom`), força (o critério de palavra forte de `enfase.py` aplicado às duas vozes) e duração (contra a do modelo levada para o ritmo de quem gravou; `pausas`). Cada marca mostra o tamanho da diferença. Elas são calculadas na leitura, então mudar um limiar muda as marcas das gravações antigas também.

## O que cada tentativa mede

Tudo local, sem modelo de linguagem. O faster-whisper (o mesmo modelo e as mesmas opções de `scripts/video/transcricao.py`) ouve a gravação sem saber o texto; o Praat mede tom e energia; `scripts/video/prosodia.py` dá as notas com os limiares de `prosodia-limiares.json`. A referência é a voz modelo medida pelo mesmo caminho. Cada número da página traz ao lado como foi medido.

## As provas no navegador

Na página antiga o áudio do ponto tocava desde o começo quando se pedia uma frase. Aqui cada frase tem o próprio arquivo, o servidor atende pedido de pedaço (`Range`) e o trecho toca pelo Web Audio. `e2e/ouvir.mjs` prova, no Chromium com microfone falso, que cada pedido toca o arquivo e o intervalo certos: ponto inteiro (modelo, gravação, juntos), frase sozinha, trecho, cena 12, troca de cena e volta. `e2e/marcas.mjs` confere as marcas de divergência e roda dois mutantes (o servidor sem a medida, a página sem o desenho), que têm de reprovar.

```
PLAYWRIGHT_CORE=<pasta do playwright-core> CHROMIUM=<binário do Chromium> node scripts/video/prototipo_treino/e2e/ouvir.mjs http://127.0.0.1:4396 <pasta das gravações falsas>
PLAYWRIGHT_CORE=<pasta do playwright-core> CHROMIUM=<binário do Chromium> node scripts/video/prototipo_treino/e2e/marcas.mjs http://127.0.0.1:4396
```

A pasta das gravações falsas tem `ponto-c9-p1.wav` (as duas frases do primeiro ponto da cena 9), `frase-c12-p1-f1.wav` e `trecho.wav` ("the Chrome extension."), em 48 kHz mono. O segundo comando precisa de pelo menos uma tentativa já gravada.
