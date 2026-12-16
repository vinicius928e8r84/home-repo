# Guia de estilo do vídeo

As regras que fazem o vídeo ter a cara do dono. O dono aprovou este guia como base em 15/12/2026.

A referência é o corte 3 da parte 1 (na VPS, `/home/factory/gravacoes/parte-1-ref/corte-3.mp4`): é a edição de que ele mais gostou e a direção da identidade dele, ainda com o que iterar. O que ele destacou nela: os motion do mapa, que já revelam aos poucos; muita demonstração; o vídeo dinâmico, que nunca fica parado; a música baixa; a legenda, que melhora a cada parte; e ele explicando.

Em 16/12 ele comentou a parte 1 v2 (`/home/factory/video-dados/retro-respostas/feedback-dono-parte-1-v2-1612.md`). Desse comentário saíram as regras 14 a 17, a legenda em uma linha (regra 5) e o limite da tela parada (regra 2). O que ele já aprovou numa edição fica gravado em `roteiro/aprovado.json`, descrito em [`aprovado.md`](aprovado.md), e a edição seguinte não pode perder.

Aqui fica a regra e como `conferir` a confere. Os valores exatos (cores, letras, tamanhos, tempos) são os do padrão de edição que `montar` lê; o padrão é [`padrao-de-edicao.md`](padrao-de-edicao.md), e o `montar` o lê de `scripts/video/montar/padrao.json`.

## Regras em vigor

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 1 Revelar aos poucos | O mapa acontece junto com a fala: cada caixa, seta e linha entra na palavra que dá nome a ela, na ordem em que o dono fala. Na gravação ele avança o mapa por tecla; na edição `montar` acerta o tempo de cada peça pela deixa | Toda peça da lista de revelação aponta para uma palavra da fala; reprova peça que entra mais de 0,3 s antes dela |
| 2 Sempre em movimento | A imagem muda pelo menos a cada 8 s: uma peça que entra, um zoom, uma troca de plano. O zoom alterna entre 100% e 112% a cada tomada nova. A troca da legenda não conta como mudança. Tela sem o dono e sem nada se mexendo dura no máximo 6 s. Um quadro do mapa que não ganha peça nova por cerca de 20 s também é tela parada, mesmo com o dono no canto e com o zoom alternando: foi o que ele achou ruim na abertura do corte 3 | Mede o maior trecho sem mudança de imagem, fora da faixa da legenda (trava `tela-parada`). Enquanto a tela é o mapa, reprova mais de 12 s sem peça nova, valor de partida que o dono calibra |
| 3 O rosto na reação | Opinião, piada ou reação: aproximação no rosto do dono. Estrutura: o mapa, com o rosto pequeno. Pelo menos 3 aproximações no rosto por parte | Conta os trechos de rosto aproximado ou em tela cheia |
| 4 Demonstração | O vídeo mostra a coisa real: o PR, o repositório, a fábrica rodando. A abertura traz a promessa em uma frase e a coisa real nos primeiros 10 s. Código na tela entra com zoom na linha de que ele fala | A lista de cortes tem uma tela real antes dos 10 s; todo trecho de código tem zoom |
| 5 Legenda calma, com ênfase | Blocos de frase, **em uma linha só, nunca duas**, parados na tela por pelo menos 1,1 s e quebrados na pontuação. A cor de destaque vai nos números e na palavra forte de cada frase, tirada do mapa de prosódia | Mede tamanho e duração de cada bloco e reprova bloco com mais de uma linha (trava `legenda-uma-linha`); compara o texto com a fala transcrita de volta, palavra por palavra; confere o destaque em cada palavra forte do mapa |
| 6 Ritmo com silêncio | Hesitação vira pausa curta. Depois da frase âncora e da piada fica um silêncio de 0,5 s ou mais, para a frase assentar. A aceleração vai só até a fala chegar a 165 palavras por minuto, com teto de 1,09 vez, e preserva a altura da voz | Mede palavras por minuto e as pausas do vídeo final; confere a pausa depois de cada âncora; compara a faixa de tom com a da gravação |
| 7 Denso | Saem os falsos começos e as tomadas repetidas. Uma definição é dita uma vez. O que repete o que já foi explicado sai, desde que a frase do roteiro continue no corte | Compara a transcrição do vídeo com o roteiro e acusa trecho repetido |
| 8 Som e marca | Voz em -14 LUFS, com pico abaixo de -1 dBFS e sem salto de volume entre trechos; música baixa e contínua, whoosh só na troca de cena, etiqueta de cena no canto | Mede volume e pico, e o volume de cada trecho contra o seguinte; confere a etiqueta em toda cena |
| 14 Mapa e motion juntos | Onde o vídeo brilha é a mistura: o mapa original revelado aos poucos (regra 1) e, por cima ou ao lado, o motion design desenhado para a fala (etiquetas, as três partes se juntando, o cartão de crédito). Nenhum dos dois sozinho. As animações do corte 3 são quase todas muito boas, e a revelação do mapa da v2 também: a edição seguinte traz as duas | Cada animação de `aprovado.json` está na edição, na frase dela (trava `animacao-aprovada`), e cada cena de mapa tem a revelação e o motion (trava `mapa-e-motion`) |
| 15 As falas soltas e as perguntas ficam | As perguntas que o dono faz a si mesmo e as falas fora do roteiro ("What the hell is a software factory?", "I don't know, 200, you tell me") trazem a personalidade e a naturalidade dele. Elas ficam no vídeo. Tirar uma delas é decisão dele, gravada em `aprovado.json` | Toda fala da última edição aprovada e toda fala solta de `aprovado.json` é ouvida na edição nova, ou tem remoção aprovada (trava `nada-some`) |
| 16 Motion importante com tempo de tela | A animação que carrega a ideia da cena fica na tela o suficiente para ser lida, sem exagero. No corte 3, a caixa "slop cannon" ficou cerca de 0,6 s: rápido demais | Cada animação de `aprovado.json` dura pelo menos o tempo mínimo dela, e a última peça fica pelo menos 1,5 s antes de sair (trava `animacao-aprovada`) |
| 17 O produto na tela | PerpetualMiner citado: a logo aparece. Produto explicado (o que ele faz, como salvar as frases): o produto funcionando, numa demonstração gravada. Crédito dito a alguém: a peça de crédito dessa pessoa. O que a fala cita e pede imagem fica na lista `visuais` de `aprovado.json` | Cada item de `visuais` tem a peça na tela na hora da deixa (trava `visual-da-mencao`) |

## A testar em amostra

O padrão de 15/12 revelava só o próprio desenho do mapa, sem texto novo por cima. Em 16/12 o dono pediu de volta o motion design do corte 3 (regra 14), que já está aprovado e não passa por amostra. As regras abaixo põem na tela elementos que ele ainda não viu. Cada uma entra em vigor depois de uma amostra de cerca de 40 s que o dono aprove.

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 9 O número na tela | Todo número dito aparece em algarismo grande na hora em que é dito | Cada número da transcrição tem uma entrada na lista de revelação |
| 10 A pergunta de quem assiste | Uma vez por cena, a dúvida do espectador entra na tela e o dono responde curto. Termo novo ganha uma linha de explicação | Todo termo da lista de termos novos do roteiro tem uma entrada |
| 11 Anotação com humor | Um comentário curto do editor na tela, no tom do dono, onde a fala pede uma piada. No máximo um por cena | Conta as anotações por cena |
| 12 Onde estamos na série | Cada parte abre e fecha com 3 s do mapa da série, a parte atual acesa e a próxima anunciada | A lista de cortes tem os dois trechos |
| 13 A frase de efeito | A frase de efeito da parte aparece escrita, com a letra do mapa, quando ele a diz | A lista de revelação tem a frase |

## Como o guia muda

Todo comentário do dono vira regra na mesma rodada em que ele comenta, e a regra vira trava por código: este arquivo descreve o gosto, e quem garante é a trava citada na terceira coluna. O registro [`regras.json`](regras.json) liga cada frase dele à trava e ao teste que a prova, e o CI reprova a regra sem trava (`regra-com-trava`, em [`travas.md`](travas.md)).

Só fica sem trava o que não dá para medir, com o motivo escrito no registro. Hoje são três julgamentos, todos do dono:

- se a mistura de mapa e motion ficou boa: o código conta as duas coisas em cada cena, e bonito não tem número;
- quando o tempo de tela de uma animação passa a ser exagero: o piso tem número, e para o teto ele só disse "não muito";
- se o motion novo das cinco etapas agrada: é uma peça que ele ainda não viu.

Uma regra em teste sobe para "em vigor" quando o dono aprova a amostra.
