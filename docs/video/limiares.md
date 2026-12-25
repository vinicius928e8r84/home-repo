# Os limiares do dono

Os números que o dono confirmou em 16/12 para as travas da retro, em [`travas/`](travas.md). Deixam de ser valores de partida. **Este é o único lugar onde eles estão escritos.** [`estilo.md`](estilo.md), [`travas.md`](travas.md) e os arquivos de [`travas/`](travas/), [`aprovado.md`](aprovado.md), [`regras/`](regras/) e as issues citam o limiar pelo nome. Quem muda um número é o dono, e muda aqui. `scripts/video/test_limiares.py` lê este arquivo e reprova se um desses números aparecer escrito em outro lugar.

| Limiar | Valor | Trava |
|---|---|---|
| Tela sem mudança de imagem, fora da faixa da legenda | 6 s | `tela-parada` |
| Mapa sem peça nova | 12 s | `tela-parada` |
| Corte de fatia a mais de 40 ms da borda de uma palavra (tempo do Whisper da tomada) | 40 ms | `treino-com-fatias` (#283) |
| Corte de fatia a menos de 25 dB abaixo da mediana da fala da tomada (RMS de 30 ms) | 25 dB | `treino-com-fatias` (#283) |
| Última peça de uma animação na tela antes de sair | 1,5 s ou mais | `animacao-aprovada` |
| Motion em tela cheia | até 40% da cena | `mapa-e-motion` |

Uma regra e um número por medida: a medida de quadro inteiro, em que a troca da legenda conta como mudança, não vale como tela parada; a `tela-parada` a substituiu, e o `conferir` tem um limite só para a mesma coisa.

## Valores de partida da `animacao-aprovada` (#213)

Valem até o dono calibrar. A trava soma o tempo das peças da animação (de `aprovado`) e mede a última peça no vídeo montado, em segundos do vídeo pronto.

| Limiar | Valor | Trava |
|---|---|---|
| `deixa_folga_s`: a deixa fica dentro do tempo da peça, com esta folga antes e depois | 0,6 s | `animacao-aprovada` (#213) |
| `parecida` e `deixa_sobra_palavras`: palavra da deixa que o Whisper trocou por outra parecida (razão de letras) e palavras intrusas entre as da deixa | 0,7 e até 2 palavras | `animacao-aprovada` (#213) |
| `assenta_minimo_s`: o `assenta_s` do item nunca vale menos que o limiar de cima | 1,5 s | `animacao-aprovada` (#213) |
| `nivel` e `area_minima`: a área de um elemento mudou entre 0,12 s antes de entrar e 0,2 s depois do fim da entrada | 24 níveis (0 a 255) em 2% ou mais dos pontos da caixa, com 60 px de margem; painel em tela cheia olha a tela toda | `animacao-aprovada` (#213) |
| `elementos_minimos`: elementos da peça que mudam a tela | metade ou mais | `animacao-aprovada` (#213) |

## Valores de partida da `visual-da-mencao` (#212)

Valem até o dono calibrar. O tempo mínimo na tela (`min_s`) é de cada item de `visuais`, em `aprovado.json`; a trava usa também os limiares de `elementos_minimos`, `nivel` e `area_minima` de cima, para a área da peça mudar no vídeo.

| Limiar | Valor | Trava |
|---|---|---|
| `entra_s`: a peça entra antes ou depois da deixa, no máximo | 0,3 s | `visual-da-mencao` (#212) |

## Valores de partida dos achados da v3

O dono ainda **não confirmou** estes números: saíram da parte 1 v3 (16/12, achados de 17/12) e valem até ele calibrar. Cada um tem a issue da trava, e as outras páginas citam pelo nome.

| Limiar | Valor | Trava |
|---|---|---|
| `fundo-diferente`: diferença entre o fundo de uma área e o do mapa | mais de 1 nível (0 a 255) e até 14, em 20.000 px ou mais, por 0,3 s ou mais | `fundo-unico` (#240) |
| `borda-reta-da-mao`: borda reta entre a mão do dono e o fundo | de 48 a 150 px | `recorte-do-dono` (#241) |
| `fantasma-apagado`: texto ou caixa apagado antes de entrar | 1 s ou mais, e sobe mais de 60 níveis em até 10 s (aviso) | `revelacao-sem-fantasma` (#242) |
| `piscada-do-mapa`: quadro do mapa que muda por um instante e volta | 10 000 px ou mais, e 11 vezes a mediana dos quadros vizinhos (experimental) | `revelacao-sem-fantasma` (#242) |
| `cursor-no-mapa`: quadros de mapa com a seta do mouse | nenhum | `cursor-no-mapa` (#242) |
| `corte-seco-nivel`: fala no ponto do corte, abaixo do forte (percentil 90 de ±2 s) | 12 dB ou menos, nos dois lados, sem queda nem subida de 12 dB; só aviso, até o dono calibrar | `corte-seco` (#243) |
| `corte-seco-buraco`: silêncio digital (nível de 10 ms em −100 dB ou menos) na voz pronta | 0,1 s ou mais a até 0,3 s de um corte reprova (o `montar` tem de pôr tom de sala de verdade); longe do corte, só aviso | `corte-seco` (#243) |
| `rosto-fora-do-lugar`: desvio do rosto nos últimos 0,4 s do take | 0,2 largura de rosto | `fim-de-take` (#244) |
| `ppm-maximo`: palavras por minuto do vídeo final, com a aceleração de 1,09 | 185 (decisão do dono em 18/12: mantém o 1,09; o roteiro segue estimado em 150 a 165 na gravação) | `ritmo` do `conferir` e regra 7 do `montar regras` |
| `aceleracao-teto`: velocidade de um trecho contra a gravação | 1,30 vez (o dono: "até 1,30") | `aceleracao-por-trecho` (#251) |
| `aceleracao-mediana`: mediana das velocidades dos trechos | 1,12 vez, a base só pouco acima da 1,09 | `aceleracao-por-trecho` (#251) |
| `aceleracao-degrau`: diferença de velocidade entre dois trechos vizinhos da mesma cena | 0,08 vez (proposta do chief em 18/12; vale até o dono calibrar) | `aceleracao-por-trecho` e regra 6 do `montar regras` |
| `pausa-da-troca`: silêncio em volta do corte entre duas passadas | 0,35 s ou mais | `bloco-trocado-na-pausa` (#251) |
| `volume-da-troca` e `sala-da-troca`: diferença entre os dois lados do corte | 3 dB na fala e 6 dB no tom de sala, no máximo | `bloco-trocado-na-pausa` (#251) |
| `rosto-da-troca`: rosto de um lado do corte contra o outro | 0,2 largura de rosto de desvio e 15% de tamanho, no máximo | `bloco-trocado-na-pausa` (#251) |

O `corte-seco-nivel` exige fala forte dos dois lados do corte, medida nos cortes reais da lista de cortes (as emendas que cortam e os cortes por dentro do trecho). Na parte 1 v3 isso dá 1 corte, o de 02:20,3. Os 33 pontos do arquivo `corte-seco.json` dos achados de 17/12 não valem como prova: dos 04:46,6 em diante os instantes dele estão 0,703 s atrasados em relação à lista de cortes, e vários cortes por dentro do trecho entre 00:59 e 02:20 estão fora do lugar; o ponto de 04:47,3 cai no meio de uma fala contínua. O que o dono ouviu em 04:46 é o `corte-seco-buraco`: 0,26 s de zeros exatos na voz, entre 04:46,35 e 04:46,61. O `conferir` dá 33 buracos que reprovam na v3 (os 6 de 0,2 s ou mais, 00:26,1, 01:50,9, 03:03,2, 03:40,8, 04:36,5 e 04:46,4, e 27 de 0,10 a 0,19 s, todos a até 0,02 s de um corte) e 2 avisos de buraco longe do corte: o silêncio digital num corte é defeito mecânico, e a v4 tem de dar 0.

## Valores de partida do roteiro (#233 e #234)

O dono ainda **não confirmou** estes números. Os de voz saem da fala dele, medida por `scripts/video/voz_perfil_medir.py` em `scripts/video/voz-perfil.json` (1050 frases limpas); o `voz` lê os dois arquivos, e as outras páginas citam pelo nome.

| Limiar | Valor | Trava |
|---|---|---|
| `frases-longas-da-parte`: parte das frases acima do p90 da fala dele (19 palavras) | até 20% | `perfil-de-voz` (#233) |
| `mediana-da-parte`: mediana de palavras por frase | de p25 a p75 da fala dele (4 a 12) | `perfil-de-voz` (#233) |
| `perguntas-da-parte`: parte das frases em pergunta | pelo menos 10% | `perfil-de-voz` (#233) |
| `apoio-por-cena`: palavra de apoio (so, just, okay, now, right) | toda cena tem uma | `perfil-de-voz` (#233) |
| `folego`: palavras sem pausa de 0,3 s | até o p90 dele (14) | `perfil-de-voz` (#233) |
| `escrita-picada-da-cena`: parte das frases da cena em sequência de 3 ou mais com até 8 palavras | até 30% | `escrita-picada` (#460, experimental) |
| `escrita-palavras`: palavras por frase em post e página (GOV.UK; roteiro não tem teto) | até 25 | `escrita` (só avisa) |
| `escrita-encaixes`: orações encaixadas numa frase | até 2 | `escrita` (só avisa) |
| `escrita-leitura`: anos de escola que o texto pede, a partir de 100 palavras | até 8 em inglês e 9 em português | `escrita` (só avisa) |
| `escrita-repetida`: palavras de conteúdo que uma frase divide com uma anterior | menos de 4, ou menos de 75% das suas, ou menos de 50% das da anterior | `escrita` (só com `--todas`) |
| `escrita-relembrar`: palavras da frase que começa com "remember" | até 6 | `escrita` (só avisa) |
| `escrita-fragmento`: palavras de cada pedaço sem verbo, em dois seguidos | mais de 3 | `escrita` (só avisa) |
| `escrita-bloco`: linhas seguidas num bloco de post | até 2 | `escrita` (só avisa) |
| `escrita-paragrafo`: letras de um parágrafo com duas frases ou mais, em post e página | até 160 | `escrita` (só avisa) |
| `escrita-conversa`: frases do texto a partir das quais “you” precisa aparecer | 3 | `escrita` (só avisa) |
| `repeticao-do-roteiro`: trios de palavras de conteúdo divididos entre pontos de cenas diferentes | até 50%, com 3 trios ou mais no ponto | `roteiro-sem-repeticao` (#234) |
| `linhas-da-faixa`: linhas de 60 letras que um ponto ocupa na faixa embaixo da câmera (o dono pediu 3 a 6 por ponto; o ponto de uma frase só também sai como experimental, e a medida real das partes 1 e 2 está no relatório) | de 3 a 6 | `faixa-legivel` (#236, experimental) |
| `portugues-no-mapa`: palavras de função do português num título, tela ou frase | menos de 5%, e nenhuma letra própria do português (ã, õ, ç, acentos) | `mapa-em-ingles` (#236) |
| `letra-da-faixa`: tamanho da letra de cada frase da faixa aberta no Chromium no tamanho de abertura, 720×200 (a letra que o A+/A- guardou) | pelo menos 24 px | `faixa-duas-linhas` (#236, decisão D90) |
| `frase-inteira-na-faixa`: altura que a frase ocupa na faixa, sem contar as marcas de ligação e de pronúncia, contra a altura da janela | cabe inteira | `faixa-duas-linhas` (#236, decisão D90) |
| `palavras-por-linha-da-faixa`: palavras de cada linha da frase na faixa, sem contar as marcas | de 2 a 5 | `faixa-duas-linhas` (#236, decisão D90) |
| `termos-novos-por-ponto`: termos do glossário cuja primeira fala cai no mesmo ponto | no máximo 1 | `passo-novo-por-ponto` (#237, experimental) |

O `aceleracao-teto` é o único número do #251 que o dono disse. A mediana e os limites da troca saíram da v3 (a base de 1,09 em todos os trechos; 61 emendas entre passadas, com 0,40 s de pausa no mínimo, o volume variando até 4,6 dB e o tom de sala até 8,5 dB entre os dois lados) e valem até ele calibrar. A `bloco-trocado-na-pausa` é experimental: diz "experimental: reprovaria" e não muda o código de saída.

## Valores de partida da `nada-some` (#209)

Valem até o dono calibrar. A trava procura cada fala por trios de palavras seguidas, dentro de uma janela do vídeo novo, para trios soltos pelo vídeo inteiro não bastarem.

| Limiar | Valor | Trava |
|---|---|---|
| `trios_minimos`: trios da fala achados no vídeo novo | 50% ou mais | `nada-some` (#209) |
| `palavras_curtas`: fala curta, que pede a sequência inteira | 2 palavras ou menos | `nada-some` (#209) |
| `janela_vezes` e `janela_minima`: tamanho da janela em que os trios contam | 2 vezes as palavras da fala, no mínimo 8 palavras | `nada-some` (#209) |
| `pausa_s` e `frase_maxima`: como o congelamento parte a edição aprovada em falas | pausa de 1 s, ou 25 palavras | `nada-some` (#209) |
| `ouvida_folga_s`: folga, antes e depois da fala solta, ao pegar o que o Whisper ouviu na edição aprovada (o segundo alvo da solta) | 0,2 s | `nada-some` (#209) |
