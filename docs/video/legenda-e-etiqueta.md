# Legenda e etiqueta de cena

Seção 7 do `padrao-de-edicao.md`, em arquivo próprio para o padrão não passar do teto de tamanho.

**Legenda** (a fala, em inglês):

- **Blocos de frase**, **em uma linha só, nunca duas** (regra do dono de 16/12). O bloco aparece de uma vez e fica parado.
  O corte mede a largura do texto na fonte do padrão (`legenda_largura.py`) e só fecha bloco que cabe na
  **largura livre** do estilo: no máximo 560 px (`legenda.largura_max`), centrada na tela (560 px cabem no corte vertical 9:16, 680 a 1.240 px) e, com o dono no canto (`legenda_x` 800), à esquerda da caixa dele (margens da #278). Palavra que não cabe sozinha para o `montar`; o `conferir` reprova `\N` e bloco mais largo.
- Cada bloco fica **no mínimo 1,10 s** na tela (`legenda.minimo`) e continua 0,45 s depois da última palavra; só some
  antes disso se o próximo bloco chegar, e então o piso é de 0,40 s (`legenda.piso`, baixado de 0,80 s porque a linha estreita parte a fala em blocos curtos) só naquele bloco. Abaixo do piso o
  bloco se junta ao vizinho se os dois couberem em uma linha; senão o `montar` para. Pausa de 0,70 s ou mais apaga a legenda.
- A quebra dos blocos prefere pontuação e evita terminar em palavra fraca ("the", "of", "and"...).
- Fonte **Shantell Sans Bold, 46 px** (instância estática `ShantellSans-Bold.ttf`), contorno preto de 2,2 px e sombra de 2,5 px
  (`legenda.sombra`). **Caneta** (`legenda.modo: caneta`): o bloco inteiro fica branco e a palavra que está sendo dita ganha um sublinhado azul (`cor_caneta`), que anda palavra a palavra; o `conferir` e o `revisar` juntam os passos num bloco só. O modo antigo, `karaoke`, continua disponível.
  Entrada de 0,08 s e saída de 0,06 s.
- Posição: embaixo, a 72 px da borda, centrada na faixa livre. Com o dono no canto direito (mapa gravado, navegador,
  VS Code), a faixa acaba antes da câmera (`legenda_x` 800).
- **Uma só cor de destaque**: amarelo (250, 204, 56, `legenda.cor_forte`). Com `legenda.destaque: rotulos`, vai nas palavras dos rótulos do mapa da cena, na primeira vez de cada uma (`montar/chave_do_mapa.py`).

**Etiqueta de cena**:

- `etiqueta.modo: helium` (`montar/helium.py`): no rodapé à esquerda (x 72, y 778), o número da cena grande em roxo, uma barra roxa e, ao lado, "CHAPTER", o nome da cena em branco e um risco fino.
- Aparece de 0,15 s a 3,05 s de cada cena.
- A numeração é contínua no vídeo inteiro (`etiqueta_base`): a parte 2 continua de onde a parte 1 parou. A primeira cena
  de uma parte pode ficar sem etiqueta (`primeira_sem_etiqueta`) quando é a continuação direta da anterior.

Cores do desenho do mapa (para referência; o padrão não desenha nada por cima): fundo (12, 12, 12), branco
(242, 242, 242), cinza (147, 152, 176), roxo (174, 62, 201), laranja (247, 103, 7), verde (9, 146, 104), vermelho
(224, 49, 49), azul (79, 114, 252).
