# Legenda e etiqueta de cena

Seção 7 do `padrao-de-edicao.md`, em arquivo próprio para o padrão não passar do teto de tamanho.

**Legenda** (a fala, em inglês):

- **Blocos de frase**, **em uma linha só, nunca duas** (regra do dono de 16/12). O bloco aparece de uma vez e fica parado.
  O corte mede a largura do texto na fonte do padrão (`legenda_largura.py`) e só fecha bloco que cabe na
  **largura livre** do estilo: no máximo 592 px (`legenda.largura_max`), dentro da faixa do corte vertical 9:16 do quadro
  (`legenda.corte_vertical`, 664 a 1.256 px, com 8 px de folga) e, com o dono no canto (`legenda_x` 800), antes da câmera
  (`legenda.camera_x`, 1.108 px). Palavra que não cabe sozinha para o `montar`; o `conferir` reprova `\N` e bloco mais largo.
- Cada bloco fica **no mínimo 1,10 s** na tela (`legenda.minimo`) e continua 0,45 s depois da última palavra; só some
  antes disso se o próximo bloco chegar, e então o piso é de 0,40 s (`legenda.piso`, baixado de 0,80 s porque a linha estreita parte a fala em blocos curtos) só naquele bloco. Abaixo do piso o
  bloco se junta ao vizinho se os dois couberem em uma linha; senão o `montar` para. Pausa de 0,70 s ou mais apaga a legenda.
- A quebra dos blocos prefere pontuação e evita terminar em palavra fraca ("the", "of", "and"...).
- Fonte **Shantell Sans Bold, 46 px** (instância estática `ShantellSans-Bold.ttf`), contorno preto de 2,5 px e sombra de 3 px
  (`legenda.sombra`). Estilo karaokê (`\k` do ASS): a palavra ainda não dita é cinza (168, 168, 168) e vira branca no instante em que é dita.
  Entrada de 0,08 s e saída de 0,06 s.
- Posição: embaixo, a 70 px da borda, centrada na faixa livre. Com o dono no canto direito (mapa gravado, navegador,
  VS Code), a faixa acaba antes da câmera (`legenda_x` 800).
- **Uma só cor de destaque**: amarelo (250, 204, 56, `legenda.cor_forte`, aplicado com `\1c`) nos números, nas palavras-chave da parte (lista `destaques`) e na **palavra
  forte** de cada frase, tirada do mapa de prosódia congelado (`prosodia.json`, formato do `voz`). O mapa é o arquivo da chave
  `prosodia` da lista de cortes ou, sem ela, o `prosodia.json` ao lado do arquivo `roteiro`. Cada frase do mapa é procurada no
  corte pelas palavras de conteúdo (a mesma busca da regra 2, com a mesma cobertura mínima) e as palavras de `forte` dentro
  dela ficam em destaque. Sem mapa, a legenda sai igual à de antes; um mapa pedido que não existe é erro. O `legendas` avisa
  quantas frases do mapa não foram achadas no corte.

**Etiqueta de cena**:

- Rodapé à esquerda, no estilo do mapa (`rodape.py`, cores de `mapa/estilo.json`, sem caixa roxa): o número da cena em
  **Shantell Sans Bold, 120 px**, roxo (`violet`), o nome da cena ao lado em 72 px, e um risco roxo feito à mão que se
  desenha por baixo do nome em 0,4 s.
- Aparece de 0,10 s a 3,10 s de cada cena, com entrada de 0,20 s e saída de 0,30 s.
- A numeração é contínua no vídeo inteiro (`etiqueta_base`): a parte 2 continua de onde a parte 1 parou. A primeira cena
  de uma parte pode ficar sem etiqueta (`primeira_sem_etiqueta`) quando é a continuação direta da anterior.

Cores do desenho do mapa (para referência; o padrão não desenha nada por cima): fundo (12, 12, 12), branco
(242, 242, 242), cinza (147, 152, 176), roxo (174, 62, 201), laranja (247, 103, 7), verde (9, 146, 104), vermelho
(224, 49, 49), azul (79, 114, 252).
