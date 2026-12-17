# O que o dono aprovou e não pode sumir

Cada parte tem um arquivo, `roteiro/aprovado.json`, ao lado do mapa de fala e do mapa de prosódia. Ele guarda o que o dono já viu numa edição e aprovou, e o que ele pediu por nome: as falas, as animações e as imagens que uma fala pede. A edição seguinte tem de trazer tudo o que está nele. As travas que leem o arquivo estão em [`travas/retro-fala.md`](travas/retro-fala.md) e [`travas/retro-imagem.md`](travas/retro-imagem.md); os números delas, em [`limiares.md`](limiares.md).

O arquivo nasceu da retro da parte 1 v2. A edição nova tinha perdido 32 trechos de fala do corte 3, e 31 deles não estavam no roteiro: a regra "toda frase do roteiro está no corte" não protegia nenhum. O editor notou que as animações do corte 3 tinham saído e escreveu isso nas notas; nenhuma trava parou a entrega.

## Quem muda o arquivo

Só a palavra do dono. Toda entrada tem `fonte`: o caminho do arquivo com a resposta dele e a data. `conferir` reprova entrada sem `fonte`, e `fonte` que aponta para arquivo que não existe.

Quem edita não tira nada do arquivo. Para tirar uma fala ou uma animação, pergunte ao dono; a resposta dele vira uma linha em `remocoes`.

## As cinco listas

```json
{
  "edicao_aprovada": {
    "arquivo": "/home/factory/gravacoes/parte-1-ref/corte-3.mp4",
    "sha256": "cf22a163a323cdb4f69663c17fb6ce5e5fdf0262679cd28e18c8a29f69373f67",
    "falas": "falas-aprovadas.json",
    "fonte": {"arquivo": "…/feedback-dono-parte-1-v2-1612.md", "quando": "2026-12-16"}
  },
  "soltas": [
    {"id": "what-the-hell", "cena": 2, "texto": "So what the hell is a Software Factory?",
     "original": {"de": 759.30, "ate": 761.22}, "depois_da_frase": 5,
     "fonte": {"arquivo": "…/feedback-dono-parte-1-v2-1612.md", "ponto": 2, "quando": "2026-12-16"}}
  ],
  "animacoes": [
    {"id": "tres-partes-juntas", "cena": 4, "deixa": "The three parts together",
     "mostra": "Agents + Triggers + Brakes viram Software Factory; sem Brakes, slop cannon",
     "origem": "corte-3 02:26,2–02:32,6; cenas3.py, juntas()",
     "min_s": 6.4, "assenta_s": 1.5, "materiais": [],
     "fonte": {"arquivo": "…/feedback-dono-parte-1-v2-1612.md", "ponto": 11, "quando": "2026-12-16"}}
  ],
  "visuais": [
    {"id": "logo-perpetualminer", "deixa": "PerpetualMiner", "peca": "logo", "quando": "primeira citação da cena",
     "min_s": 2.0, "materiais": [{"arquivo": "…/icone.svg", "sha256": "…"}],
     "fonte": {"arquivo": "…/feedback-dono-parte-1-v2-1612.md", "ponto": 14, "quando": "2026-12-16"}}
  ],
  "remocoes": [
    {"alvo": "soltas/what-the-hell", "motivo": "…", "fonte": {"arquivo": "…", "quando": "…"}}
  ]
}
```

| Lista | O que guarda | Quem lê |
|---|---|---|
| `edicao_aprovada` | A última edição que o dono aprovou: o arquivo, o sha256 e `falas`, a transcrição dela frase a frase, feita uma vez pelo `conferir` e congelada | `nada-some` |
| `soltas` | As falas fora do roteiro que ficam: perguntas, comentários, o crédito dito. Fala fora do roteiro não sai sem decisão registrada (trava `fala-solta-decidida`, #222). Cada uma com o texto, o tempo no original e a frase do roteiro que vem antes dela | `nada-some`; `candidatas`, que passa a achar as tentativas dela; o pedido do garimpo |
| `animacoes` | As animações que o dono aprovou, cada uma presa a uma `deixa` (as palavras da fala em que ela entra), com o que mostra, de onde veio, o tempo mínimo na tela (`min_s`), o tempo que a última peça fica antes de sair (`assenta_s`) e os arquivos de que precisa (`materiais`, cada um com sha256). A revelação do mapa de uma cena também é uma animação: no lugar de `min_s`, ela diz quantas `pecas` tem | `animacao-aprovada`, `material-presente` |
| `visuais` | O que uma fala cita e pede imagem: a logo do produto citado (só na primeira citação de cada cena; nas seguintes, pelo menos uma com visual variado), a demonstração do produto explicado, a peça de crédito | `visual-da-mencao`, `material-presente` |
| `remocoes` | O que o dono mandou tirar. `alvo` é `lista/id`, `falas/<n>` para uma fala da edição aprovada, ou `mapa-e-motion/cena-<n>` para uma cena de mapa que o dono manda ficar só com a revelação ou só com o motion (`mapa-e-motion`) | Todas: o que está aqui não reprova |

## O que o editor faz com ele

Antes de montar, leia o arquivo: toda fala, toda animação e todo visual que está nele entra na edição.

- **Falta um arquivo de `materiais`.** Pare e peça o arquivo. Não siga sem a animação e não troque a fonte por outra.
- **A edição nova fica sem algo que a anterior tinha.** Pergunte ao dono antes da entrega. Uma nota no relatório não basta: na parte 1 v2 o editor anotou que as animações do corte 3 tinham saído e entregou, e o dono achou o vídeo pior nesses pontos.

## Como a edição declara que cumpriu

A lista de cortes da parte ganha, em cada peça que cumpre uma entrada, a chave `aprovado` com o `lista/id`. `conferir` procura a deixa na transcrição do vídeo pronto e confere que a peça está na tela naquele tempo, pelo tempo mínimo, e que a área dela muda no vídeo quando ela entra.

## Como o `conferir` o usa

`python -m scripts.video conferir <video> --so aprovado --aprovado roteiro/aprovado.json`: o leitor (`scripts/video/aprovado.py`) reprova a entrada sem `fonte` ou com `fonte` que não existe, e a trava `nada-some` procura cada fala da edição aprovada e de `soltas` no vídeo. A busca é por transcrição do Whisper, que erra, e já deu falso positivo num vídeo aprovado; por isso a `nada-some` é **experimental** (`"experimental": true` no registro, como a #222): a fala que falta aparece como "experimental: reprovaria" e não muda o código de saída. O leitor continua reprovando. Antes, uma vez: `conferir --congelar --aprovado roteiro/aprovado.json` transcreve a edição aprovada e grava o arquivo de `falas` com o sha256 do vídeo; depois não transcreve de novo. `candidatas --soltas roteiro/aprovado.json` acha as tentativas das soltas.

Cada solta pode trazer `no_corte_3`, o tempo (mm:ss.cc) em que ela está na edição aprovada. O congelamento grava, em `soltas` do arquivo de falas, as palavras que o Whisper ouviu ali (do tempo até a duração de `original`, com 0,2 s de folga). A solta passa se o vídeo novo traz o texto do dono **ou** essas palavras: o Whisper erra o mesmo som do mesmo jeito nos dois vídeos ("existential questions" sai "crease extension"), e sem isso o próprio corte 3 reprovaria. Sem `no_corte_3`, ou sem palavras ouvidas naquele tempo, vale só o texto do dono.

### As travas `material-presente` e `animacao-aprovada`

`python -m scripts.video conferir <video> --parte partes/<parte>.json --aprovado roteiro/aprovado.json --so material,animacoes`.

- **`material`**: cada arquivo de `materiais` de `animacoes` e `visuais` existe e tem o sha256 gravado (sha256 vazio conta como ausente), e cada fonte do padrão de edição está instalada (`fc-list`) ou em `scripts/video/fontes-tipo/`; a Shantell Sans só conta quando a parte tem `motions`. A mesma conferência roda no `montar` quando o json da parte diz onde está o arquivo (`"aprovado": "roteiro/aprovado.json"`, na raiz do json, relativo à `--raiz`); sem essa chave o `montar` só confere as fontes. Ela roda antes de qualquer etapa que gere vídeo (`preparar`, `regras`, `plano`, `lista` e `folha` ficam livres): se falta algo, ele para, diz o arquivo, onde é usado e o `de_onde`, e sai com erro. Não há substituição.
- **`animacoes`**: a peça que cumpre um item de `animacoes` leva, na parte, a chave `aprovado` com `animacoes/<id>`: em cada item de `motions` e em `revelar` de uma cena (`"aprovado": "animacoes/revelacao-what-it-is"`). O `montar` aceita a chave e confere que ela é `animacoes/<id>` ou `visuais/<id>`. Peça com chave e sem desenho no vídeo reprova.

O item que está em `remocoes` não reprova. A `animacao-aprovada` é **experimental** até o dono calibrar (aparece como "experimental: reprovaria" e não muda o código de saída); a `material-presente` reprova de verdade. A deixa é achada por palavras parecidas (o Whisper escreve "Potato, Laura 10" onde se diz "Poteto, Lauren Tan"): vale a deixa com metade das palavras, na ordem.

## Quando o arquivo cresce

- O dono aprova uma edição: `edicao_aprovada` passa a ser ela, e as falas dela são congeladas.
- O dono elogia uma animação ou pede uma imagem: entra em `animacoes` ou `visuais`, na mesma rodada do comentário.
- O dono diz que uma fala fica: entra em `soltas`.

## A parte 1

A semente da parte 1, tirada do corte 3, da v2 e do comentário de 16/12, está em `/home/factory/video-dados/retro-respostas/aprovado-parte-1.json`: 9 falas soltas, 8 animações (5 do corte 3, 3 da v2) e 3 visuais. Ela vai para `roteiro/aprovado.json` quando a pasta da parte existir em `video-dados`.

O dono disse que as animações do corte 3 são "quase todas muito boas" e citou cinco por nome. As outras 12 estão na semente em `a_decidir_pelo_dono`, fora das listas: entram em `animacoes` as que ele marcar.
