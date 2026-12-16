# Padrão de edição — motion, ritmo da imagem e recorte por dentro

Continuação do [padrão de edição](padrao-de-edicao.md). Os números ficam no mesmo `scripts/video/montar/padrao.json` (seções
`motion` e `regras`).

Seção `motion` do padrão: margens da janela (0,10 s antes, 0,25 s depois), saída (0,30 s), duração da entrada (0,38 s), adianto sobre a
palavra (0,10 s) e borda do furo do dono. Seção `regras`: 6 s parado sem o dono, 12 s de mapa sem peça nova, 1,5 s da última peça,
40% de motion em tela cheia.

## 1. As duas regras de ritmo da imagem

O comando `regras` confere, além das três regras do dono, mais duas, que também param o `tudo`:

| # | Regra | Como o `montar` confere |
|---|---|---|
| 4 | **Sem imagem parada e sem o dono por mais de 6 s.** | Junta os trechos seguidos em que o dono não aparece (mapa em tela cheia, painel de motion por cima da câmera ou do terminal) e mede o maior vão entre duas mudanças de imagem (peça que entra, sai ou pulsa; vídeo rodando). Limite: `regras.parado_sem_dono`. |
| 5 | **O ritmo das peças.** Com o dono no canto, o mapa não fica mais de 12 s sem peça nova; a última peça de cada motion fica pelo menos 1,5 s em tela; o motion em tela cheia não passa de 40% da cena. | Peça nova é revelação do mapa ou peça de motion; a troca de cena conta. Limites: `regras.mapa_sem_peca`, `regras.ultima_peca`, `regras.motion_cheio`. |

## 2. Recorte por dentro do take

Take bom com falso começo, gaguejo ou repetição colado no fim da fala não é trocado: o trecho ganha
`recorte` (o texto que sai) e `fala_fim` (a hora em que a última palavra que fica acaba; sem ele o `montar` recusa). A fala acaba
exatamente no `fala_fim`, os 0,30 s de folga são completados com tom de sala do próprio original e o trecho seguinte começa 0,15 s
antes da palavra dele. A regra 3 não acusa "fala colada" nesse trecho, mas lista o recorte em `regras.md` ("Recorte por dentro do
take"), e cada um vai para as marcas do dono.

## 3. Motion

O motion gráfico é a chave `motions` da lista de cortes: peças desenhadas pelo `montar` (sem programa de fora), cada uma com a
hora tirada da fala. A letra é a do mapa (Shantell Sans, em `scripts/video/fontes-tipo/`), e as cores são as do mapa.

- **Janela**: `cena`, `de` e `ate`. Cada ponta é uma deixa (`"together"`, ou `{"na": deixa, "vez": 2, "depois": 0.3}`), a borda de um
  trecho (`{"trecho": 42, "fim": true}`) ou `"@inicio"`/`"@fim"` da cena.
- **Onde aparece**: `"ancora": "mapa"` desenha por cima do mapa gravado, com o dono no canto. `"painel": "dono"` cobre o mapa e deixa
  o dono; `"painel": "cheio"` cobre a tela inteira (conta para o teto de 40% da cena e para a regra 4). O painel pode ter uma `imagem` de fundo
  (um quadro do mapa, por exemplo): assim o mapa fica na tela com o dono no canto mesmo quando a gravação daquele trecho mostra outra coisa. Painel com imagem de fundo não entra na conta dos 40%: o que está na tela é o mapa.
- **Peças** (`elementos`): `texto`, `caixa`, `etiqueta`, `etiquetas` (fileira que quebra a linha sozinha), `imagem`, `linha`, `risco`,
  `barra`, `forma`, `cartao` e `video` (toca um arquivo dentro do motion; `corte` tira a sobra da gravação antes de caber na caixa). Cada peça tem `x`, `y`, a deixa `na` e um `efeito` de
  entrada: `sobe`, `esq`, `dir`, `pop`, `traco` ou `some`. `sai` tira a peça numa deixa; `pulsos` e `niveis` mexem nela depois.
- A peça entra 0,10 s antes da palavra. Deixa que não é dita na cena, deixa fora da janela, efeito ou tipo desconhecido e motion em
  cima de mapa em tela cheia são erros do `montar`, com o nome do motion.
- O mapa em tela cheia (`coberturas`) pode acabar junto com um trecho: `"ate_trecho": 9`.
