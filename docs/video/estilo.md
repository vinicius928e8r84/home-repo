# Guia de estilo do vídeo

As regras que fazem o vídeo ter a cara do dono. O dono aprovou este guia como base em 15/12/2026.

A referência é o corte 3 da parte 1 (na VPS, `/home/factory/gravacoes/parte-1-ref/corte-3.mp4`): é a edição de que ele mais gostou e a direção da identidade dele, ainda com o que iterar. O que ele destacou nela: os motion do mapa, que já revelam aos poucos; muita demonstração; o vídeo dinâmico, que nunca fica parado; a música baixa; a legenda, que melhora a cada parte; e ele explicando.

Em 16/12 ele comentou a parte 1 v2 (`/home/factory/video-dados/retro-respostas/feedback-dono-parte-1-v2-1612.md`). Desse comentário saíram as regras 14 a 18, a legenda em uma linha (regra 5) e o limite da tela parada (regra 2). O que ele já aprovou numa edição fica gravado em `roteiro/aprovado.json`, descrito em [`aprovado.md`](aprovado.md), e a edição seguinte não pode perder.

Os números dos limiares (tela parada, mapa sem peça nova, tempo da última peça, motion em tela cheia) estão escritos num lugar só, [`limiares.md`](limiares.md); este guia os cita e não os repete. Onde a terceira coluna diz **a construir (#issue)**, a trava ainda não roda: quem edita confere à mão e escreve no relatório como conferiu.

Aqui fica a regra e como `conferir` a confere. Os valores exatos (cores, letras, tamanhos, tempos) são os do padrão de edição que `montar` lê; o padrão é [`padrao-de-edicao.md`](padrao-de-edicao.md), e o `montar` o lê de `scripts/video/montar/padrao.json`.

## Regras em vigor

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 1 Revelar aos poucos | O mapa acontece junto com a fala: cada caixa, seta e linha entra na palavra que dá nome a ela, na ordem em que o dono fala. Na gravação ele avança o mapa por tecla; na edição `montar` acerta o tempo de cada peça pela deixa | Toda peça da lista de revelação aponta para uma palavra da fala; reprova peça que entra mais de 0,3 s antes dela |
| 2 Sempre em movimento | A imagem nunca fica parada: sempre entra uma peça, há um zoom, uma troca de plano ou o dono se mexendo. O zoom alterna entre 100% e 112% a cada tomada nova. A troca da legenda não conta como mudança. O tempo máximo de tela sem mudança é um só, o limiar de tela do dono. Um quadro do mapa que passa muito tempo sem peça nova também é tela parada, mesmo com o dono no canto e com o zoom alternando: foi o que ele achou ruim na abertura do corte 3 | Reprova a imagem congelada e, na trava `tela-parada` (#211), o maior trecho sem mudança de imagem fora da faixa da legenda além do limiar de tela do dono (a troca da legenda não conta) e o maior tempo sem peça nova enquanto a tela é o mapa. O `montar` já recusa as duas pelo plano, antes de gravar (trava `montar-tela-parada`) |
| 3 O rosto na reação | Opinião, piada ou reação: aproximação no rosto do dono. Estrutura: o mapa, com o rosto pequeno. Pelo menos 3 aproximações no rosto por parte | Conta os trechos de rosto aproximado ou em tela cheia |
| 4 Demonstração | O vídeo mostra a coisa real: o PR, o repositório, a fábrica rodando. A abertura traz a promessa em uma frase e a coisa real nos primeiros 10 s. Código na tela entra com zoom na linha de que ele fala | A lista de cortes tem uma tela real antes dos 10 s; todo trecho de código tem zoom |
| 5 Legenda calma, com ênfase | Blocos de frase, **em uma linha só, nunca duas**, parados na tela por pelo menos 1,1 s e quebrados na pontuação. A cor de destaque vai nos números e na palavra forte de cada frase, tirada do mapa de prosódia | Mede tamanho e duração de cada bloco; confere cada palavra da legenda com o som dela no próprio take, dentro do corte; confere o destaque em cada palavra forte do mapa. **A construir (#214):** reprova bloco com mais de uma linha (trava `legenda-uma-linha`). O `montar` já só grava bloco de uma linha que cabe na tela e fica o bastante para ler (travas `montar-legenda-uma-linha` e `montar-legenda-que-se-le`) |
| 6 Ritmo com silêncio | Hesitação vira pausa curta. Depois da frase âncora e da piada fica um silêncio de 0,5 s ou mais, para a frase assentar. A aceleração fica em 1,09 vez, e a fala do vídeo final vai até 185 palavras por minuto (o roteiro estima 150 a 165 na gravação), e preserva a altura da voz | Mede palavras por minuto e as pausas do vídeo final; mede no som do vídeo a pausa depois de cada âncora e de cada piada que o roteiro marca (`ancoras` e `piadas` na fala, trava `pausa-depois-da-ancora`, #208: menos de 0,5 s reprova, com a minutagem; roteiro sem marca fica como não medido); compara a faixa de tom com a da gravação |
| 7 Denso | Saem os falsos começos e as tomadas repetidas. Uma definição é dita uma vez. O que repete o que já foi explicado sai, desde que a frase do roteiro continue no corte | Compara a transcrição do vídeo com o roteiro e reprova a sequência de 7 palavras dita duas vezes |
| 8 Som e marca | Voz em -14 LUFS, com pico abaixo de -1 dBFS e sem salto de volume entre trechos; música baixa e contínua, whoosh só na troca de cena, etiqueta de cena no canto | Mede volume e pico, e o volume de cada trecho contra o seguinte; confere a etiqueta (a caixa roxa no canto) no meio da janela dela, em toda cena; reprova a cena sem ela |

## Regras da retro de 16/12

Em vigor como regras de estilo desde 16/12. Nenhuma trava delas roda ainda no `conferir`: cada linha diz a issue que a constrói, e o que o `montar` já recusa antes de gravar (as travas `montar-…` de [`travas/montar.md`](travas/montar.md)).

| Princípio | Regra | Como `conferir` confere |
|---|---|---|
| 14 Mapa e motion juntos | Onde o vídeo brilha é a mistura: o mapa original revelado aos poucos (regra 1) e, por cima ou ao lado, o motion design desenhado para a fala (etiquetas, as três partes se juntando, o cartão de crédito). Nenhum dos dois sozinho. O motion em tela cheia não toma a cena inteira: o mapa continua aparecendo. As animações do corte 3 são quase todas muito boas, e a revelação do mapa da v2 também: a edição seguinte traz as duas | **A construir (#213):** cada animação de `aprovado.json` está na edição, na frase dela (trava `animacao-aprovada`). **Trava `mapa-e-motion` (#217):** cada cena de mapa tem a revelação e o motion, com o motion em tela cheia dentro do limiar do dono |
| 15 As falas soltas e as perguntas ficam | As perguntas que o dono faz a si mesmo e as falas fora do roteiro ("What the hell is a software factory?", "I don't know, 200, you tell me") trazem a personalidade e a naturalidade dele. Fala fora do roteiro não sai por isso: ela só sai com uma decisão registrada, do garimpo ou do dono, com o motivo. Tirar uma que ele aprovou é decisão dele, gravada em `aprovado.json` | **A construir (#209, #222):** toda fala da última edição aprovada e toda fala solta de `aprovado.json` é ouvida na edição nova, ou tem remoção aprovada (trava `nada-some`); toda fala solta ouvida nas gravações tem decisão registrada (trava `fala-solta-decidida`) |
| 16 Motion importante com tempo de tela | A animação que carrega a ideia da cena fica na tela o suficiente para ser lida, sem exagero. No corte 3, a caixa "slop cannon" ficou cerca de 0,6 s: rápido demais. O piso é o limiar de última peça do dono | **A construir (#213):** cada animação de `aprovado.json` dura pelo menos o tempo mínimo dela, e a última peça fica na tela o limiar do dono antes de sair (trava `animacao-aprovada`). `montar regras` já reprova a última peça de um motion abaixo do limiar e o motion em tela cheia acima do limiar (trava `montar-ritmo-das-pecas`) |
| 17 O produto na tela | PerpetualMiner citado: a logo aparece só na primeira citação de cada cena; nas citações seguintes da mesma cena, pelo menos uma traz um visual variado (logo, demonstração ou animação). Produto explicado (o que ele faz, como salvar as frases): o produto funcionando, numa demonstração gravada. Crédito dito a alguém: a peça de crédito dessa pessoa. O que a fala cita e pede imagem fica na lista `visuais` de `aprovado.json` | **Construída (#212, experimental):** cada item de `visuais` tem a peça na tela na hora da deixa, e a cena com mais de uma citação tem um visual numa das seguintes (trava `visual-da-mencao`) |
| 18 Take bom sujo: recorte por dentro | Um take bom com uma sujeira no meio (falso começo, gaguejo, palavra repetida: "is that the, the question") não se descarta nem se corta colado: recorta-se só a sujeira, por dentro do take, e fica uma ocorrência limpa ("the question") | **Construída (#221, experimental até o dono calibrar o ruído do ouvido):** nenhuma palavra ouvida fora do texto ou repetida dentro de um trecho da edição entregue, salvo exceção que o dono aprovou (trava `take-limpo`). `montar` recorta por dentro o que o trecho lista em `cortar`, com cauda e cabeça em tom de sala e a emenda medida (trava `montar-recorte-interno`), e o recorte do fim do trecho: o trecho com `recorte` precisa de `fala_fim`, cada recorte sai em `regras.md`, e a emenda com volume que não casa ou com clique para a montagem (trava `montar-recorte-por-dentro`) |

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

Todo comentário do dono vira regra na mesma rodada em que ele comenta, e a regra vira trava por código: este arquivo descreve o gosto, e quem garante é a trava citada na terceira coluna. O registro [`regras/`](regras/), descrito em [`retro.md`](retro.md), liga cada frase dele à trava e ao teste que a prova, e a trava `regra-com-trava` (#216, em [`travas/retro-processo.md`](travas/retro-processo.md)) reprova no CI a regra sem trava.

Só fica sem trava o que não dá para medir, com o motivo escrito no registro. Hoje são três julgamentos, todos do dono:

- se a mistura de mapa e motion ficou boa: o código conta as duas coisas em cada cena, e bonito não tem número;
- quando o tempo de tela de uma animação passa a ser exagero: o piso tem número, e para o teto ele só disse "não muito";
- se o motion novo das cinco etapas agrada: é uma peça que ele ainda não viu.

Uma regra em teste sobe para "em vigor" quando o dono aprova a amostra.
