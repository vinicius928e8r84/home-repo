# Os limiares do dono

Os números que o dono confirmou em 16/12 para as travas da retro, em [`travas/`](travas.md). Deixam de ser valores de partida. **Este é o único lugar onde eles estão escritos.** [`estilo.md`](estilo.md), [`travas.md`](travas.md) e os arquivos de [`travas/`](travas/), [`aprovado.md`](aprovado.md), [`regras/`](regras/) e as issues citam o limiar pelo nome. Quem muda um número é o dono, e muda aqui. `scripts/video/test_limiares.py` lê este arquivo e reprova se um desses números aparecer escrito em outro lugar.

| Limiar | Valor | Trava |
|---|---|---|
| Tela sem mudança de imagem, fora da faixa da legenda | 6 s | `tela-parada` |
| Mapa sem peça nova | 12 s | `tela-parada` |
| Última peça de uma animação na tela antes de sair | 1,5 s ou mais | `animacao-aprovada` |
| Motion em tela cheia | até 40% da cena | `mapa-e-motion` |

Uma regra e um número por medida: a medida de quadro inteiro, em que a troca da legenda conta como mudança, não vale como tela parada; a `tela-parada` a substituiu, e o `conferir` tem um limite só para a mesma coisa.

## Valores de partida dos achados da v3

O dono ainda **não confirmou** estes números: saíram da parte 1 v3 (16/12, achados de 17/12) e valem até ele calibrar. Cada um tem a issue da trava, e as outras páginas citam pelo nome.

| Limiar | Valor | Trava |
|---|---|---|
| `fundo-diferente`: diferença entre o fundo de uma área e o do mapa | mais de 1 nível (0 a 255) e até 14, em 20.000 px ou mais, por 0,3 s ou mais | `fundo-unico` (#240) |
| `borda-reta-da-mao`: borda reta entre a mão do dono e o fundo | de 48 a 150 px | `recorte-do-dono` (#241) |
| `fantasma-apagado`: texto ou caixa apagado antes de entrar | 1 s ou mais, e sobe mais de 60 níveis em até 10 s (experimental) | `revelacao-sem-fantasma` (#242) |
| `cursor-no-mapa`: quadros de mapa com a seta do mouse | nenhum | `cursor-no-mapa` (#242) |
| `corte-seco-nivel`: fala no ponto do corte, abaixo do forte | 12 dB ou menos, nos dois lados, sem queda nem subida de 12 dB | `corte-seco` (#243) |
| `rosto-fora-do-lugar`: desvio do rosto nos últimos 0,4 s do take | 0,2 largura de rosto | `fim-de-take` (#244) |

O `corte-seco-nivel` exige fala forte dos dois lados do corte: 33 pontos na v3, o primeiro em 04:47,3 (o corte que o dono ouviu). Os pontos de 05:10,9, 05:29,3 e 05:43,4 têm um lado forte e o outro com queda ou subida de 12 dB ou mais (cauda ou ataque): não entram.

## Valores de partida da `nada-some` (#209)

Valem até o dono calibrar. A trava procura cada fala por trios de palavras seguidas, dentro de uma janela do vídeo novo, para trios soltos pelo vídeo inteiro não bastarem.

| Limiar | Valor | Trava |
|---|---|---|
| `trios_minimos`: trios da fala achados no vídeo novo | 50% ou mais | `nada-some` (#209) |
| `palavras_curtas`: fala curta, que pede a sequência inteira | 2 palavras ou menos | `nada-some` (#209) |
| `janela_vezes` e `janela_minima`: tamanho da janela em que os trios contam | 2 vezes as palavras da fala, no mínimo 8 palavras | `nada-some` (#209) |
| `pausa_s` e `frase_maxima`: como o congelamento parte a edição aprovada em falas | pausa de 1 s, ou 25 palavras | `nada-some` (#209) |
| `ouvida_folga_s`: folga, antes e depois da fala solta, ao pegar o que o Whisper ouviu na edição aprovada (o segundo alvo da solta) | 0,2 s | `nada-some` (#209) |
