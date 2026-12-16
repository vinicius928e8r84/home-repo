# Guia de estilo do vídeo

As regras que fazem o vídeo ter a cara do dono. O dono aprovou este guia como base em 15/12/2026.

A referência é o corte 3 da parte 1 (na VPS, `/home/factory/gravacoes/parte-1-ref/corte-3.mp4`): é a edição de que ele mais gostou e a direção da identidade dele, ainda com o que iterar. O que ele destacou nela: os motion do mapa, que já revelam aos poucos; muita demonstração; o vídeo dinâmico, que nunca fica parado; a música baixa; a legenda, que melhora a cada parte; e ele explicando.

Aqui fica a regra e como `conferir` a confere. Os valores exatos (cores, letras, tamanhos, tempos) são os do padrão de edição que `montar` lê; o padrão é [`padrao-de-edicao.md`](padrao-de-edicao.md), e o `montar` o lê de `scripts/video/montar/padrao.json`.

## Regras em vigor

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 1 Revelar aos poucos | O mapa acontece junto com a fala: cada caixa, seta e linha entra na palavra que dá nome a ela, na ordem em que o dono fala. Na gravação ele avança o mapa por tecla; na edição `montar` acerta o tempo de cada peça pela deixa | Toda peça da lista de revelação aponta para uma palavra da fala; reprova peça que entra mais de 0,3 s antes dela |
| 2 Sempre em movimento | A imagem muda pelo menos a cada 8 s: uma peça que entra, um zoom, uma troca de plano. O zoom alterna entre 100% e 112% a cada tomada nova. Sem o dono na tela (mapa em tela cheia, motion em painel), o limite cai para 6 s. Com o dono no canto, o mapa não fica mais de 12 s sem peça nova | Mede o maior trecho sem mudança de imagem. `montar regras` reprova antes de gravar: regra 4 (6 s sem o dono) e regra 5 (12 s de mapa sem peça nova) |
| 3 O rosto na reação | Opinião, piada ou reação: aproximação no rosto do dono. Estrutura: o mapa, com o rosto pequeno. Pelo menos 3 aproximações no rosto por parte | Conta os trechos de rosto aproximado ou em tela cheia |
| 4 Demonstração | O vídeo mostra a coisa real: o PR, o repositório, a fábrica rodando. A abertura traz a promessa em uma frase e a coisa real nos primeiros 10 s. Código na tela entra com zoom na linha de que ele fala | A lista de cortes tem uma tela real antes dos 10 s; todo trecho de código tem zoom |
| 5 Legenda calma, com ênfase | Blocos de frase, de uma linha só (até 28 caracteres), parados na tela por pelo menos 1,1 s e quebrados na pontuação. A cor de destaque vai nos números e na palavra forte de cada frase, tirada do mapa de prosódia | Mede tamanho e duração de cada bloco (`montar` recusa bloco que não cabe em uma linha e bloco que fica menos de 0,25 s na tela, `legenda.na_tela_minimo`: é o sinal de palavras fora de ordem no tempo, que `montar` agora põe em ordem ao casar o texto com a transcrição); compara o texto com a fala transcrita de volta, palavra por palavra; confere o destaque em cada palavra forte do mapa |
| 6 Ritmo com silêncio | Hesitação vira pausa curta. Depois da frase âncora e da piada fica um silêncio de 0,5 s ou mais, para a frase assentar. A aceleração vai só até a fala chegar a 165 palavras por minuto, com teto de 1,09 vez, e preserva a altura da voz | Mede palavras por minuto e as pausas do vídeo final; confere a pausa depois de cada âncora; compara a faixa de tom com a da gravação |
| 7 Denso | Saem os falsos começos e as tomadas repetidas. Uma definição é dita uma vez. O que repete o que já foi explicado sai, desde que a frase do roteiro continue no corte. Take bom com falso começo, gaguejo ou repetição não é trocado nem descartado: o pedaço ruim sai por dentro do take (recorte por dentro), os 0,30 s depois da última palavra que fica são tom de sala do próprio original, a fala seguinte entra 0,15 s depois, e cada recorte vai listado nas marcas para o dono ouvir | Compara a transcrição do vídeo com o roteiro e acusa trecho repetido. O trecho com `recorte` precisa de `fala_fim`; `montar regras` lista cada recorte em `regras.md` |
| 8 Som e marca | Voz em -14 LUFS, com pico abaixo de -1 dBFS e sem salto de volume entre trechos; música baixa e contínua, whoosh só na troca de cena, etiqueta de cena no canto | Mede volume e pico, e o volume de cada trecho contra o seguinte; confere a etiqueta em toda cena |
| 14 Motion junto com o mapa | O motion gráfico (cartão, crédito, etiquetas, caixas) entra misturado com o mapa em revelação progressiva: a peça nasce na palavra que dá nome a ela, por cima do mapa ou num painel. Motion que o dono aprovou numa versão não é trocado na seguinte | Cada peça de `motions` aponta para uma deixa da fala; `montar` recusa deixa que não é dita na cena ou que cai fora da janela do motion |
| 15 Motion com tempo em tela, sem exagero | A peça importante fica tempo bastante para ser lida: a última peça de cada motion fica pelo menos 1,5 s. O motion em tela cheia não passa de 40% da cena | `montar regras`, regra 5 |
| 16 Falas soltas e perguntas ficam | A pergunta ao espectador, a frase solta e o fecho falado ("What the hell is a Software Factory?", "Right?", "okay?") fazem parte do jeito do dono e não saem por serem curtos ou fora do roteiro. Na dúvida, a fala fica e vai para as marcas | Sem trava por código ainda: as marcas listam cada fala do corte anterior que ficou fora, para o dono marcar "volta" ou "sai" |
| 17 Produto na tela | PerpetualMiner citado: a logo aparece, só na primeira citação de cada cena; nas citações seguintes da cena, pelo menos uma tem visual variado (logo, demonstração ou animação). Produto explicado: o produto funcionando, em vídeo | Sem trava por código ainda: conferido na folha de contato |
| 18 Crédito com o nome certo | Quem é citado aparece com nome, arroba e a fonte (palestra, endereço), conferidos na fonte antes de ir para a tela. A Trust Ladder é de Lauren Tan (@poteto) | Sem trava por código ainda: o crédito vai nas marcas para o dono conferir |

## A testar em amostra

O padrão de 15/12 revela só o próprio desenho do mapa, sem texto novo por cima. As regras abaixo põem elementos novos na tela. Cada uma entra em vigor depois de uma amostra de cerca de 40 s que o dono aprove.

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 9 O número na tela | Todo número dito aparece em algarismo grande na hora em que é dito | Cada número da transcrição tem uma entrada na lista de revelação |
| 10 A pergunta de quem assiste | Uma vez por cena, a dúvida do espectador entra na tela e o dono responde curto. Termo novo ganha uma linha de explicação | Todo termo da lista de termos novos do roteiro tem uma entrada |
| 11 Anotação com humor | Um comentário curto do editor na tela, no tom do dono, onde a fala pede uma piada. No máximo um por cena | Conta as anotações por cena |
| 12 Onde estamos na série | Cada parte abre e fecha com 3 s do mapa da série, a parte atual acesa e a próxima anunciada | A lista de cortes tem os dois trechos |
| 13 A frase de efeito | A frase de efeito da parte aparece escrita, com a letra do mapa, quando ele a diz | A lista de revelação tem a frase |

## Como o guia muda

Todo comentário do dono vira regra escrita na mesma rodada em que chega, não na parte seguinte. Uma regra só conta como em vigor de fato quando tem trava por código provada; enquanto não tem, a coluna da direita diz "sem trava por código ainda" e a conferência vai para as marcas.

Na retro da parte, o comentário de gosto do dono vira regra aqui; o que o código podia ter pegado vira trava em [`travas.md`](travas.md). Uma regra em teste sobe para "em vigor" quando o dono aprova a amostra.
