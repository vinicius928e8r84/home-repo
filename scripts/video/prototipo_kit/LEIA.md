# Kit de gravação do bloco D (protótipo descartável)

Responde a uma pergunta: o dono grava melhor com uma tela por cena, uma faixa de texto flutuante abaixo da câmera e três passadas seguidas? Vale para a gravação do bloco D (parte 2, cenas 9 a 12). Depois dela, apague a pasta ou promova o que serviu.

Montar a página:

```
python -m scripts.video.prototipo_kit.montar
```

Lê `bloco_d.json` e um `cena_N.json` por cena (pauta, direção de cena e o texto da 1ª passada com as marcas de fala), o `dados.json` e o `tentativas.jsonl` do treino v2 e, para a figura e a lista de peças, as páginas do mapa das cenas 11 e 12 (`p2-c11.html` e `p2-c12.html` com as camadas em `img/`, feitas pela tarefa home-mapas-todas e lidas de `/tmp/protos-web/mapas-todas/record`; `--mapa` troca a pasta; o link que o kit mostra é o mapa no tldraw, em `mapas` do `bloco_d.json`, com as teclas em `mapa_teclas`; o montador acrescenta `?tudo=1&foco=1` ao link, que abre o mapa completo e sem menus, e o endereço real vem da variável `KIT_MAPAS`: `KIT_MAPAS=http://<host>:8091/mapas-todas/tldraw/ python -m scripts.video.prototipo_kit.montar`), e escreve a página estática em `/tmp/protos-web/kit-bloco-d/`: `index.html` (o kit) e `faixa.html` (o lançador e a faixa). Não altera o treino. `--saida`, `--treino`, `--mapa` e `--kit` trocam os caminhos.

A interface do kit e da faixa é toda em inglês (voto do dono, issue #253). O título e a ideia de cada ponto e a tela de cada cena vêm do treino em português; o `titulo`, a `ideia` e a `tela` escritos no `bloco_d.json` valem no lugar deles.

A faixa abre numa janela flutuante de 720x200 (Document Picture-in-Picture, só em https, no Chrome ou no Edge; o Opera GX não tem, e o lançador manda abrir no Chrome com um botão que copia o link), que fica por cima da janela gravada e fora da gravação. Mostra o ponto inteiro em texto corrido e, por padrão, só as marcas de fala ligada (ligação, som que some, contrações); o botão `marks+` liga as outras. Tamanho, letra, fundo e marcas ficam no localStorage.

A passada 3 (livre) tem definição de pronto: cada `cena_N.json` traz `cobrir`, de 3 a 6 itens `{"id": "c11-k1", "ponto": "c11-p1", "texto": "..."}` (texto em inglês, até 48 letras, todo ponto da cena com ao menos um item). A faixa mostra a lista pequena enquanto ele fala e, no fim, ele marca o que cobriu (`web/cobrir.js`). O montador copia a lista para o `dados.js` e escreve as quatro num `cobrir.json`, para o treino mostrar a mesma.

Um ponto pode ter o texto só do kit: `"texto_do_kit": true` (na cena 9, o prompt que o dono fala em voz alta enquanto o ditado escreve no Claude Code). Esse ponto precisa de `titulo` e `ideia`, vale no lugar do ponto do treino com o mesmo id, tem o tempo estimado pelo ritmo das outras frases da cena, e as deixas dele só precisam usar palavras da fala.

O montador recusa linha com mais de 5 palavras, âncora que não está no texto do treino e frase que não é a do treino, e diz qual.

As marcas do texto estão em `marcas.py`: `~` forma fraca, `*` palavra forte, `^` antes da vogal tônica, `(x)` som que some, `[t]` t rápido, `{t}` t travado, `_` ligação, `_<som>` ligação com som de ponte, `/` e `//` pausas, `↘` e `↗` entonação, `§N` entra a peça N do mapa.

Testes: `python -m unittest scripts.video.test_prototipo_kit scripts.video.test_prototipo_kit_faixa scripts.video.test_prototipo_kit_falado`.
