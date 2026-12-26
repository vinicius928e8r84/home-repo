# Post do X: do pedido à lista do dono

Vale para post novo e para refazer um que voltou com nota.

## 1. A frase dele vem primeiro

Todo pedido de post abre com uma frase literal do dono sobre aquele assunto, com a fonte (nota, áudio, chat, data). O gancho nasce dela. Nota que ele deixou no post vale como frase.

Sem frase, o post espera: mande ao dono uma pergunta curta, por exemplo "o que você pensou quando viu isso?". Fato e número sustentam o gancho; quem o abre é a frase.

## 2. O pedido ao Neon

Um assunto por pedido, com estes campos:

```text
A PESSOA: uma só, com nome de função, e o que quebrou no trabalho dela agora
ESTRUTURA: uma das seis da seção 3
FRASE DELE (literal, com a fonte):
NOTA DELE (se o post voltou):
FATOS (cada um conferido, com a fonte):
PROIBIDO AFIRMAR:
TRAVADAS (frases dele que ficam palavra por palavra):
EXEMPLOS: posts que ele aprovou, inteiros, e pares de antes e depois
FORMA: até 280 letras por parte, bloco de até 2 linhas no celular
```

Escreva para essa pessoa, por "you" no singular. Nunca para uma plateia: nada de "people", "everyone", "developers" nem conselho que sirva a qualquer um.

O pedido nunca proíbe nome de IA, empresa ou ferramenta. Até 26/12 proibia, e o post que comparava quatro IAs saiu sem dizer qual ganhou. Só nome de pessoa fica fora.

Número entra na escala de um dia: "90 loaves in a month" dão três ao dia, o que não espanta. Se não espanta quem faz isso todo dia, o fato não abre o post.

A opinião dele entra como afirmação dele, inteira, sem "I think" nem "In my view". A `unslop` e as regras de roteiro e legenda ficam fora do pedido: elas mandam cortar a atitude que ele quer.

Depois, uma sessão nova do Neon lê em voz alta e muda só o bloco que falhar. Leia o que ela trocou antes de aceitar.

Exemplos reais, só na VPS, em `~/video-dados/persona/posts/tres-2512/neon/`:

- `t6.pedido.txt`: a escrita, com um post só. Os campos acima mandam: nele falta a FRASE DELE e sobram regras de roteiro.
- `t3.pedido.txt`: a leitura em voz alta, com vários posts.

## 3. Seis estruturas

É a ordem das ideias que se copia, nunca a frase. Os exemplos são inventados; os reais ficam na VPS.

| Estrutura | Abre | Prova | Fecha |
|---|---|---|---|
| Suspeita testada | a desconfiança dele, dita sem filtro: "I thought the oven was lying to you about the heat" | o teste que ele fez, com o nome de cada coisa testada | a dúvida que sobrou |
| Pergunta que mede | um número da vida dela que ela nunca contou: "How long did your oven sit empty today?" | o número dele, que espanta | o que ele mudou |
| Dor com número | a cena irritante, com o tempo exato: "You know how annoying it is to wait 40m for one loaf" | o antes e o depois | o que não piorou |
| Bronca | o defeito que está acontecendo com ela: "Your timer is burning your bread" | por que acontece, em duas linhas | a atitude dele e "do you still...?" |
| Voto com nomes | quem ganhou, pelo nome | quantos concorreram, como ele julgou, o placar inteiro | a ressalva que enfraquece o dado |
| Lista para guardar | uma linha que diz por que a lista serve: "You can only order the bread you can name" | 6 a 14 termos, sem explicar | nada, a lista fecha |

As quatro primeiras saíram de posts que ele aprovou. "Voto com nomes" nasceu de uma nota dele num post que escondia os nomes, e "Lista para guardar" veio de um post de outra pessoa que ele trouxe. Essas duas ele ainda não julgou num post dele.

## 4. O formato

| Formato | Quando serve |
|---|---|
| Texto sem imagem | uma coisa que aconteceu e se entende sem ver nada |
| Texto com imagem | dois ou mais números ou resultados que o olho compara numa olhada |
| Vídeo de 8 a 15 s | algo que se mexe ou muda; começa pelo resultado e funciona mudo |
| Thread | a prova só cabe numa segunda parte, e a primeira já vale sozinha |
| Artigo | passo a passo ou comparação que a pessoa vai querer guardar |

O «Seu dia» sugere um deles em cada ideia, com o motivo (`FORMATOS` em `scripts/aprender/seu_dia.py`). É ponto de partida: falta post dele medido em cada formato para provar.

## 5. Ele escolhe o gancho

O post chega com 2 ou 3 ganchos de ideias diferentes em "Trocar texto", o melhor já na frente. Mesma ideia com outras palavras conta como um. Todos passam pelos mesmos checks, porque ele pode escolher qualquer um.

## 6. Os checks

- `texto.problemas()` de `scripts/posts_x/texto.py` volta vazio (o arquivo chega à `main` com a [PR 590](https://github.com/vinicius928e8r84/home-repo/pull/590)).
- O [check de escrita](video/escrita.md) roda com `--tipo post --idioma en --spec ARQUIVO`, no post inteiro, com todas as partes da thread num arquivo só. Cada gancho vai montado no post dele. Espere o comando terminar e relate todos os lados que ele mostrar (`spec`, `copy`, `funcao`, `volta`). A spec segue o [modelo](video/revisor/spec-modelo.md); sem ela, o lado `spec` não roda.
- Se o comando sair com 1 e a linha `VOLTA`, o post não vai à lista do dono. Leia os motivos, refaça a partir do fato e não da frase, e rode de novo. Voltou três vezes: o assunto é fraco. Troque de fato, ou leve ao dono uma pergunta em vez do post. O lado `volta` também erra ([a medida](video/escrita-post.md#o-lado-que-devolve-o-post)): se o motivo for falso, leve o post com esse motivo escrito.
- Uma foto a 390 px mostra no máximo 2 linhas por bloco e imagem legível.

Quem julga o gancho é o dono: a pergunta `p-gancho` [saiu do check de post](video/escrita.md#o-revisor). Antes de entregar, compare o gancho com os que ele aprovou.

## 7. A fila pesada

Pedido e check de texto são espera de rede: rode direto, um por vez. `crew.py pesado` fica para imagem, vídeo e áudio.
