# Retro da gravação, eixo 8: o que a edição compensa (16/12)

Continuação de [`retro-gravacao.md`](retro-gravacao.md). O dono acrescentou em 16/12, à noite: a edição pode melhorar artificialmente o sotaque, a compreensibilidade e a articulação e tirar os erros, então gravar "meio ruim" passa a ser aceitável. Este documento mede cada recurso nas gravações dele, diz o que o `montar` e o `conferir` já fazem, e propõe a trava de cada um. Nada aqui muda código nem `padrao-de-edicao.md`: é proposta, e o dono decide na página de voto.

## Resumo

- **A edição já faz a maior parte.** Aceleração de 1,09 com a altura preservada, hesitação encurtada, tom de sala na emenda, zoom de 100% e 112%, equalização e redução de ruído já estão no `montar`, e o `conferir` já trava quase todas.
- **Três recursos faltam e valem a pena:** aceleração por trecho (hoje é fixa), troca de uma palavra ou frase pela mesma de outra passada, e o corte no movimento.
- **Dois não valem:** o DeepFilterNet não melhorou nada medido no microfone dele, e ênfase artificial na palavra forte é desnecessária, porque ele já marca a palavra forte.
- **A edição não compensa quatro coisas:** a melodia da frase, o erro de gramática, a naturalidade e a presença de câmera. É nelas que a gravação e o shadow diário continuam valendo.
- **Efeito no processo:** os três takes por ponto e o shadow frase a frase no dia de gravar podem sair. As três passadas da cena inteira dão à edição o mesmo estoque de palavras limpas.

## O que foi medido

Tudo local e sem custo: as mesmas transcrições e gravações do documento principal, mais o ffmpeg (`atempo`, `rubberband`), o Praat e o DeepFilterNet 0.5.6 (binário aberto, rodando na VPS). Scripts e saídas em `/home/factory/video-dados/retro-gravacao/` (`edicao_texto.py`, `edicao_som.py`, `emendas.py`).

**Ritmo por trecho do corte** (trechos de 6 palavras ou mais, antes de acelerar):

| | Parte 1 | Parte 2 |
|---|---|---|
| Trechos | 67 | 43 |
| Palavras por minuto: 10% mais lentos / mediana / 10% mais rápidos | 117 / 156 / 189 | 143 / 168 / 183 |
| Trechos que já passam de 165 | 27 | 26 |
| Com 1,09 fixo, trechos que passam de 190 | 18 | 10 |
| Com 1,09 fixo, trechos que continuam abaixo de 150 | 19 | 2 |
| Trechos que pediriam mais de 1,15 para chegar a 165 | 21 | 5 |

**Pausas, hesitações e erros que sobram no corte:**

| | Parte 1 | Parte 2 |
|---|---|---|
| Hesitações de mais de 0,26 s no meio da frase | 28 | 44 |
| Tempo que a regra de pausas do `montar` tira | 12,2 s (2,8%) | 21,9 s (4,4%) |
| "uh" e "um" transcritos, bruto / corte | 4 / 0 | 0 / 0 |
| Recomeços que ficaram no corte | 12, em 9 trechos | 14, em 11 trechos |
| Palavras de pouca certeza no corte | 48 de 1.086 | 27 de 1.347 |
| Dessas, com a mesma palavra clara em outro ponto da gravação | 36 | 24 |
| Dessas, com a mesma palavra clara entre as mesmas vizinhas | 1 | 15 |

**Emendas** (o que muda no som de um lado para o outro do corte, no cru):

| | Parte 1 | Parte 2 |
|---|---|---|
| Emendas por minuto pronto | 11,6 | 5,1 |
| Salto de altura na emenda, mediana | 2,3 semitons | 2,6 semitons |
| Salto de altura num fim de frase sem corte, mediana | 2,2 semitons | 3,4 semitons |
| Salto de volume na emenda, mesma gravação / gravações diferentes | 1,7 dB / não há | 0,9 dB / 3,4 dB |

**Aceleração e realce** em dois trechos (parte 1, cena 5: 49 s e 98 palavras; parte 2, cena 2: 66 s e 157 palavras), transcritos de novo em cada versão. Em todas, a altura da voz ficou a menos de 5 cents do cru.

| Versão | Certeza média do Whisper, parte 1 / parte 2 | Palavras de pouca certeza, parte 1 / parte 2 |
|---|---|---|
| Cru | 0,853 / 0,950 | 8,2% / 1,9% |
| 1,09 (`atempo`, o que o `montar` usa) | 0,844 / 0,945 | 8,0% / 3,8% |
| 1,15 | 0,855 / 0,939 | 7,8% / 3,8% |
| 1,20 | 0,844 / 0,953 | 8,0% / 1,9% |
| 1,30 | 0,846 / 0,953 | 8,2% / 1,9% |
| 1,30 (`rubberband`) | 0,823 / 0,941 | 11,9% / 1,9% |
| Cadeia de voz do `montar` | 0,868 / 0,951 | 10,1% / 1,9% |
| DeepFilterNet | 0,843 / 0,951 | 9,1% / 2,5% |
| DeepFilterNet + equalização do `montar` | 0,863 / 0,956 | 9,1% / 1,9% |

Nenhuma versão se separa do cru além do ruído da medida: nem a aceleração piora, nem o realce melhora.

**Palavra forte** (9 áudios dele no treino novo, 8 com palavra forte; 26 palavras fortes e 71 comuns, sem as 3 trocadas): a forte sai 4,3 dB mais alta, 1,8 semitom mais aguda e 31% mais longa que as outras. Diferença das médias de todas as palavras juntas; script `forte.py` e saída `forte.json` em `/home/factory/video-dados/retro-gravacao/`. Uma primeira medida avulsa deu 3,4 dB para a intensidade e 30% para a duração, sem script salvo; não reproduzida, trocada por esta.

**É limite da medida:**

- A certeza do Whisper é um substituto pobre para "um nativo entende com facilidade". Ela não caiu até 1,30, e isso só prova que a máquina ainda entende. Quanto dá antes de soar artificial é ouvido: a página de voto traz o mesmo trecho em cinco velocidades.
- A amostra de aceleração tem 98 e 157 palavras. Uma palavra a mais ou a menos muda 1 ponto percentual.
- O Whisper costuma apagar "uh" e "um" da transcrição. O zero do corte não prova que não há nenhum.
- As medidas de emenda são do som. Nenhuma medida de imagem foi feita: se o corte se vê, só olhando.

## O que a pesquisa diz

Resumos conferidos na fonte (Crossref).

- **Acelerar um pouco ajuda quem tem sotaque; acelerar muito atrapalha mais quem tem mais sotaque.** Ouvintes nativos deram as melhores notas de sotaque e de compreensão à fala de segunda língua um pouco mais rápida que o natural do falante, com a velocidade mudada por computador; muito rápida e muito lenta foram pior (Munro e Derwing, 2001, doi:10.1017/S0272263101004016). Nenhuma versão desacelerada foi preferida (Munro e Derwing, 1998, doi:10.1111/1467-9922.00038). Do ritmo normal para o rápido a compreensão cai, e cai mais para o falante de sotaque mais forte (Anderson-Hsieh e Koehler, 1988, doi:10.1111/j.1467-1770.1988.tb00167.x).
- **Tirar pausa rende mais do que tirar reparo.** Para soar fluente pesam as pausas e a velocidade; os reparos pesam pouco (Bosker e outros, 2013, doi:10.1177/0265532212455394).
- **O corte some quando há movimento.** Um quarto dos cortes entre dois pontos de vista da mesma cena passou sem ser notado, e um terço quando o corte coincidia com um começo de movimento (Smith e Henderson, 2008, doi:10.16910/jemr.2.2.6). O estudo é com cinema, não com vídeo de uma pessoa falando para a câmera.
- **A palavra forte no lugar certo é o que mais ajuda o ouvinte** (Hahn, 2004, doi:10.2307/3588378). O estudo é sobre o lugar da ênfase, não sobre reforçá-la na edição.
- **DeepFilterNet** é redução de ruído para fala em banda cheia (Schröter e outros, 2022, doi:10.1109/ICASSP43922.2022.9747055). Tira ruído; não muda articulação nem sotaque.

**Sem fonte:** não achei estudo sobre trocar uma palavra por outra tomada, sobre o corte em J ou L, nem sobre o zoom na emenda. O que se diz sobre eles é prática de editor.

## Recurso por recurso

| Recurso | Ganho | Risco de soar falso | Já existe? | Trava que garante que não se nota |
|---|---|---|---|---|
| 1 Aceleração com a altura preservada | Compreensão e sotaque percebido sobem com um pouco mais de velocidade (Munro e Derwing). Leva os trechos lentos para perto de 165 | Baixo até 1,09. Acima disso, só o ouvido diz. Um fator fixo passa do ponto nos trechos já rápidos: 10 de 43 na parte 2 passam de 190 | Sim, fixa: 1,09 no vídeo inteiro (`ritmo.velocidade`). `estilo.md`, regra 6, já pede "só até 165", e o `montar` não faz por trecho | Existe: velocidade até 1,09, até 165 palavras por minuto, altura a ±0,5 semitom (`conferir`, `altura`). **A construir:** fator por trecho = o que falta para 165, com o teto que o dono votar; nenhum trecho acima de 185 depois de acelerar; trechos vizinhos com no máximo 0,05 de diferença |
| 2 Encurtar pausas e hesitações | O maior ganho de fluência percebida (Bosker). Tira de 3% a 4% do tempo | Baixo: só silêncio sai. Risco é tirar a pausa que era de propósito | Sim: hesitação acima de 0,26 s vira 0,15 s; fim de frase vira 0,45 s | Existe: emenda sem estalo, fala inteira (regra 3). A pausa de 0,5 s depois da frase âncora e da piada é medida desde a issue #208 (trava `pausa-depois-da-ancora`) |
| 3 Tirar falso começo e "uh" | Pequeno para a fluência percebida (Bosker), maior para parecer seguro. Sobram 12 a 14 recomeços por parte | Médio: corte no meio da frase é o que mais se ouve e se vê | Em parte: a lista de takes escolhe trechos, e o `conferir` acusa repetição de 7 palavras ou mais. Ninguém tira o recomeço curto | **A construir:** o `candidatas` marca cada recomeço do trecho escolhido e propõe o corte; o corte só entra se cair em silêncio de 0,08 s ou mais, e conta como emenda nas travas de som |
| 4 Cortes invisíveis | O espectador nota menos a montagem | Baixo no som: o salto de altura na emenda (2,3 a 2,6 semitons) é igual ao de um fim de frase sem corte. No volume o salto entre gravações diferentes é de 3,4 dB no cru | Sim: nivelamento por tomada, tom de sala com 15 ms de transição, rampas de 10 e 20 ms, zoom de 100% e 112% a cada tomada. Não existem: corte no movimento, corte em J ou L, fusão no som | Existe: salto de volume até 3 dB entre trechos, sem estalo na emenda. **A construir:** medir a diferença de imagem entre o último quadro antes e o primeiro depois do corte; emenda no mesmo zoom com diferença pequena é pulo visível e reprova. O corte em J ou L só serve quando a imagem troca de tela, e a regra 1 do dono limita isso |
| 5 Trocar a palavra pela de outra passada | Articulação: na parte 2, 24 das 27 palavras fracas do corte têm a mesma palavra clara em outro ponto, e 15 têm entre as mesmas vizinhas | Alto se for a palavra solta: muda a melodia da frase e o movimento da boca. Baixo se for o bloco inteiro entre duas pausas | Não. O `montar` emenda tentativas diferentes só em vírgula ou ponto | **A construir:** trocar só o bloco entre duas pausas, nunca a palavra solta; mesma gravação ou mesmo dia; altura e volume do bloco a menos de 2 semitons e 3 dB dos vizinhos; a boca coberta por zoom ou pela tela; cada troca listada no relatório do `montar` |
| 6 Realce de voz e equalização | Clareza e volume igual entre tomadas. Na medida de certeza, nem a cadeia atual nem o DeepFilterNet se separam do cru | DeepFilterNet zera o som entre as palavras, e silêncio absoluto pode soar artificial (palpite: é para ouvir na página de voto) | Sim: corte em 80 Hz, redução de ruído (`afftdn`), equalização com +2,5 dB em 3,4 kHz, compressor, de-esser, limitador | Existe: volume final, pico, salto entre trechos. Proposta: não trocar a cadeia. DeepFilterNet só se uma gravação vier com ruído que o `afftdn` não tire |
| 7 Ênfase na palavra forte | Pequeno: ele já marca a forte (4,3 dB e 1,8 semitom acima das outras) | Alto no som: ganho numa palavra só soa como erro de mixagem | Na legenda, sim: a cor de destaque vai na palavra forte (`estilo.md`, regra 5). No som, não | Proposta: não fazer no som. A ênfase continua na legenda e no zoom |

## O que a edição não compensa

- **A melodia da frase.** Subir, descer, onde respirar: nenhum recurso acima muda isso sem soar sintético. Continua sendo aquisição, no shadow diário.
- **O erro de gramática e a palavra errada.** A edição só corta. Se a frase errada era a única, a cena perde a frase.
- **A naturalidade e a presença de câmera.** Vêm da gravação.
- **Velocidade muito abaixo do alvo.** 21 trechos da parte 1 pediriam mais de 1,15.

## Efeito no processo de gravação

| Esforço de hoje | Para que servia | O que a edição faz no lugar | Pode sair? |
|---|---|---|---|
| Três takes por ponto, ponto a ponto | Ter uma versão limpa de cada frase | Três passadas da cena inteira dão três versões de cada frase; a troca de bloco usa a melhor | Sim |
| Parar e recomeçar quando erra | Não deixar erro no take | Recomeço e hesitação saem na edição | Sim: errou, repete a frase e segue |
| Gravar o próprio áudio antes de gravar a cena | Conferir a articulação antes | A articulação do corte vem da escolha (1,9% de palavras fracas no corte contra 5,7% no bruto) | Sim |
| Shadow frase a frase no dia | Articulação e ritmo do take | Aceleração por trecho e pausas cuidam do ritmo; a troca de bloco, da palavra | Em parte: ficam os termos difíceis da cena (até 2 min) |
| Shadow diário, fora do dia de gravar | Melodia, sotaque, inglês | Nada | Não |

Isso reforça o desenho 2 do documento principal e não muda a estimativa dele (45 min para o bloco D). A troca que o dono precisa conhecer: quanto mais a edição compensa, mais emendas o vídeo tem, e emenda é o que as regras dele de 16/12 mais vigiam. As três passadas inteiras seguram isso, porque a passada inteira vale mais que a emenda.

## A regra do cru

Pedido do dono: a gravação crua fica guardada, e as medidas de evolução do inglês usam o cru, nunca o editado.

- **Hoje:** o `inventario` já guarda o sha256 de cada original em `originais.json`. O `medir` aceita qualquer arquivo.
- **Proposta de trava:** a medida de evolução (palavras por minuto, recomeços, pausas, palavras de pouca certeza, faixa de altura, por sessão) só roda sobre arquivo cujo sha256 está em `originais.json`, e recusa o resto. O registro guarda a medida com o sha256 ao lado.
- **A base já existe:** as colunas "bruto" da tabela do documento principal são o cru das partes 1 e 2.

**Prova que falta:** o ouvido do dono para o teto de aceleração (está na página de voto). A troca de bloco e o corte de recomeço não existem no `montar`; o que está aqui é quanto haveria para trocar, não o resultado da troca.
