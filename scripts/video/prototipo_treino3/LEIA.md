# Treino v3 do bloco D (protótipo descartável)

Responde a uma pergunta: o dono treina a naturalidade melhor numa página só de escuta, com as marcas de fala ligada da faixa, uma escada de shadowing e a lista do que cobrir na passada livre? Vale para a gravação do bloco D (parte 2, cenas 9 a 12). Depois dela, apague a pasta ou promova o que serviu. O treino v2 (`prototipo_treino`, porta 4396) continua no ar até o dono aprovar este.

Montar a página:

```
python -m scripts.video.prototipo_treino3.montar
```

Lê o texto do kit (`prototipo_kit/bloco_d.json` e os `cena_N.json`, a fonte do texto, das marcas e da lista `cobrir`), o `dados.json` e o `tentativas.jsonl` do treino v2 (só para saber que palavras o dono erra) e escreve a página estática em `/tmp/protos-web/treino-v3/`. Servir: `python3 -m http.server 4400 --bind 127.0.0.1 --directory /tmp/protos-web/treino-v3`. `--saida`, `--pasta`, `--historico` e `--kit` trocam os caminhos; `--voz` troca a voz modelo; `--sem-rede` monta só com a voz já guardada.

A página montada toca sozinha em qualquer servidor de arquivos. Para gravar e comparar, ela precisa do servidor do protótipo:

```
python -m scripts.video.prototipo_treino3.servidor --porta 4396
```

Ele serve a pasta montada e ouve as tomadas do dono com o faster-whisper de `scripts/video/transcricao.py` (cerca de 3,5 GB de memória, 2 threads). A interface é toda em inglês.

## Gravar e comparar

O botão Record (tecla R) grava de uma vez o que está selecionado no degrau: um grupo, uma frase, um parágrafo ou a cena inteira. O servidor guarda a gravação em `~/video-dados/treino-v3/gravacoes/`, transcreve e alinha com o texto do kit. Cada palavra sai clara, faltou (riscada na página), trocada (com o que foi ouvido) ou fraca (certeza abaixo de 0,5). Forma falada e forma escrita valem as duas: wanna e want to, gonna, gotta, lemme, kinda, sorta, gimme, dunno, outta, lotta, 'cause e because. Cada tomada vira uma linha em `~/video-dados/treino-v3/tentativas.jsonl`; a montagem ainda não lê esse arquivo.

Medido em 17/12: uma cena de 33 s leva cerca de 45 s para ser comparada.

## O que a página tem

- As marcas são as da faixa: a página carrega o `marcas.js`, o `cobrir.js` e o `base.css` do kit (o montador copia os três; aqui não há cópia). Fala ligada sempre à mostra (ligação, som que some, contrações escritas como se dizem); o botão `marks+` liga o resto (sílaba tônica, palavra forte, forma fraca, T americano, pausas, entonação).
- A escada, por cena: grupos de palavras (3 por vez; uma ligação nunca é cortada e a pausa fecha o grupo, em `escada.py`), frase, parágrafo (um ponto da pauta), cena inteira e, no fim, dizer livre.
- Laço (`once`, `along` para falar junto, `echo` com um silêncio do mesmo tamanho para repetir) e velocidade 0.8 ou 1.0.
- Só as palavras difíceis da lista atual (`palavras_dificeis`, lida do `tentativas.jsonl` e do `dados.json` do treino v2: hoje callers e seam) ficam destacadas no texto com a dica de pronúncia em cima; a página antiga segue a mesma lista. Palavra errada sem dica escrita para a montagem (`erros.py`); a dica entra em `treino.json` ou no `bloco_d.json` do kit.
- Dizer livre: a mesma lista `cobrir` que a faixa mostra na passada 3, pelo mesmo `cobrir.js`. Ele fala sem texto e, no fim, marca o que cobriu.

## A voz modelo

`voz.py` pede a voz ao edge-tts (`en-US-AndrewNeural`, velocidade natural) com o texto do kit sem as marcas, e guarda o mp3 e o tempo de cada palavra em `~/video-dados/treino-v3/voz/<nome da voz>/` (`TREINO_V3_PASTA` troca a pasta). A voz só é pedida de novo quando o texto, a voz ou a velocidade mudam. Outra voz para comparar: `--voz en-US-ChristopherNeural --saida /tmp/protos-web/treino-v3/christopher`; cada voz fica na sua pasta e uma não apaga a outra. O 0.8 é o mesmo áudio esticado pelo ffmpeg (`atempo`), para a ligação continuar ligada. A página toca wav (corte exato por palavra), convertido com `nice -n 19` e uma thread.

`ligado.py` mede se a voz segue as marcas: cada ligação marcada conta como ligada quando o serviço dá menos de 50 ms entre as duas palavras, e cada T rápido no fim de palavra conta como rápido quando a voz não para por mais de 40 ms (curva de tom do `scripts/video/acustica.py`). O montador imprime a conta e as ligações soltas, grava `medida.json`, e a página mostra as soltas com arco tracejado. A voz que diz outra palavra que não a do kit para a montagem.

Limite da medida: os 50 ms são do tempo que o serviço informa, não do áudio. Uma voz pode dizer um T cheio, sem voz por mais de 100 ms, e ainda contar como ligada (Christopher em `delete or`, cena 10).

Testes: `python -m unittest scripts.video.test_prototipo_treino3`.
