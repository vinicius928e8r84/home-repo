# Processo de vídeo: da ideia ao YouTube

Fonte única de como um vídeo do dono é feito. Quem trabalha numa etapa lê a seção dela e segue; o porquê de cada escolha está em [`docs/adr/0003-processo-de-video.md`](../adr/0003-processo-de-video.md). O estilo da edição está em [`estilo.md`](estilo.md) e o registro, as medidas e o painel em [`registro.md`](registro.md).

A ferramenta `scripts/video/` é o contrato descrito aqui: um comando passa a existir quando o ticket dele fecha, e até lá a etapa é feita à mão seguindo a mesma entrada, saída e critério de pronto.

O dono aprovou este processo em 15/12/2026. As respostas dele, sem cortes, estão em `/home/factory/video-dados/retro-respostas/respostas-1512.txt`.

## O que o processo persegue

Nesta ordem: o dono **espontâneo** na câmera, com a personalidade dele; o **inglês** dele claro e fluente, medido em toda gravação; e o vídeo pronto cada vez mais rápido, com a mesma cara.

## As três regras-base

1. **Ensaiar e gravar são sessões separadas.** O ensaio repete à vontade e é onde o inglês melhora. A gravação só captura: a cena inteira, com as palavras do dono, em no máximo 3 tomadas.
2. **Uma ferramenta só.** Todo passo repetível é um comando de `scripts/video/`. O agente julga (qual tomada, que peça revelar) e registra o motivo; ele escreve código só dentro de `scripts/video/`, com teste.
3. **Checagem antes do dono.** Cada regra do dono é uma checagem que reprova sozinha. Um vídeo só chega a ele com as checagens verdes e a revisão por IA feita.

## As nove etapas

O alvo é o tempo do dono numa parte de 6 a 7 minutos: 2h45 no total.

| Etapa | Quem faz | Entra | Sai | Pronta quando | Alvo |
|---|---|---|---|---|---|
| 1 Ideia | O dono fala; a IA resume | Um áudio do dono de 5 a 10 min | `ideia.md`: a promessa em 1 frase, para quem é, de 5 a 8 cenas com 1 linha cada, a prova real que aparece | O dono aprova a promessa e a ordem | 15 min |
| 2 Roteiro e mapa | Um worker escreve; `voz` confere; o dono comenta | `ideia.md`, a transcrição do áudio, o perfil de voz, a lista de termos difíceis | O mapa de fala e o mapa em passos no tldraw | `voz` dá zero problemas; cada termo difícil tem dica e saída segura; cada cena do mapa abre em tela cheia; o dono aprova em até 2 rodadas | 45 min |
| 3 Ensaio | O dono; a página de ensaio ouve e registra | O mapa de fala, com as marcas de fala | O registro do ensaio e os termos que ainda não saem | Cada cena saiu inteira uma vez, sem recomeçar; cada termo difícil foi entendido em 2 de 3 tentativas | 25 min |
| 4 Gravação | O dono; `cena` confere cada cena | O mapa de fala, o mapa em passos e o OBS no padrão | Um arquivo por tomada, o registro, a lista de cobertura | Toda cena tem uma tomada verde; nenhuma passou de 3 tomadas; a cobertura não acusa cena faltando | 45 min |
| 5 Takes | `candidatas`, `medir` e `folhas` preparam; o Gemini 4 Neon escolhe, por `assistir`; `checar` aprova | Os arquivos e o registro da gravação | `escolhas.json` e `regravar.md` | As 3 regras do dono passam e toda cena ou frase tem uma escolha com motivo | 0 min |
| 6 Edição | `montar`, com o padrão de edição; o editor escreve só a lista de revelação | `escolhas.json`, o padrão, o mapa | Vídeo 1080p, legenda, capítulos, rascunho de newsletter e artigo | `montar` terminou sem violação das 3 regras | 0 min |
| 7 Revisão | `conferir`, depois o revisor por IA, depois o dono | O vídeo montado | Os comentários de cada nível e a versão final | `conferir` verde; cada comentário do revisor resolvido ou recusado com motivo; o dono aprova em até 2 rodadas | 20 min |
| 8 Publicação | `publicar` envia; o dono libera, no degrau 1 | Vídeo, título, descrição com capítulos, legenda, miniatura | O link do YouTube | O vídeo está público | 10 min |
| 9 Retro da parte | `painel` compara; a IA propõe | O registro da parte, com os comentários do dono | O painel, uma mudança para a parte seguinte e uma regra por comentário do dono | Cada comentário do dono virou regra, checagem ou recusa com motivo; o dono escolheu a mudança | 5 min |

Cada etapa é uma tarefa curta, com arquivo de entrada e de saída. Um worker faz uma etapa e fecha; nenhuma sessão atravessa etapas. O registro guarda as horas e os tokens de cada sessão, e o painel mostra o custo por parte.

## 2 Roteiro e mapa

O roteiro nasce do áudio da ideia, escrito por um worker só, em até 2 rodadas com o dono.

### O mapa de fala

Por cena, três **âncoras** e o que aparece na tela:

- a **frase âncora**, que carrega a cena;
- o **exemplo** do dono: um PR, um número, um erro que aconteceu;
- a **ponte** para a cena seguinte.

O resto da cena o dono diz na hora.

### A voz: conversa, não apresentação

O texto soa como o dono contando a um amigo. Os movimentos que fazem isso:

- abrir a cena apontando para a coisa na tela ou com uma pergunta ("See this PR?");
- frases curtas, uma ideia por linha, com as contrações da fala ("there's", "you're");
- o número concreto antes da conclusão ("Thirty files changed. All checks passed.");
- pergunta e resposta curta ("You know what I was doing? Literally anything else.");
- a emoção e o humor dele, inclusive rir de si ("And before you judge whoever wrote this... Yeah. It's my repo."); admissão pessoal só entra se for verdade;
- uma frase de efeito dele por parte.

Um exemplo que o dono deu, para a direção e não para copiar:

| Como estava | Na voz dele |
|---|---|
| "And the crazy part here is that just one single feature needs sixteen files." | "You see these orange files? That's a report button. Sixteen files for a freaking report button." |

`voz` roda em todo roteiro contra o perfil de voz (`conteudo/voz-vinicius.md`, que é local e fica fora de commit) e reprova frase longa, forma sem contração e construção de texto escrito.

### As marcas de fala

O mapa de fala marca, em cada âncora, o que o ensaio vai treinar:

- a **palavra forte** da frase;
- as **ligações** da fala corrida (connected speech): onde duas palavras se juntam e onde um som cai;
- os **termos difíceis** da parte, cada um com dica de pronúncia e **saída segura**: outra forma de dizer a mesma coisa ("the files that call it" no lugar de "callers").

Termo que quem assiste não conhece entra na lista de termos novos do roteiro, e ganha explicação na edição.

### O mapa em passos

O mapa no tldraw é preparado para a gravação:

- cada cena é um quadro que enche a tela inteira, em 100%, com o fundo de uma cor só até a borda; o dono troca de cena com uma tecla, sem arrastar;
- dentro da cena, as peças entram uma a uma, na ordem da fala, cada uma numa tecla. Quem assiste acompanha o raciocínio junto com ele.

## 3 Ensaio

### Shadowing por unidade

A página de ensaio toca a voz modelo em cinco tamanhos: o **parágrafo**, a **frase**, o **trecho** da frase, **três palavras** e a **palavra**. Cada unidade toca sozinha, isolada das vizinhas, e repete em laço até o dono mandar parar. Ele escolhe a fala do meio de uma cena, ou uma palavra dentro dela, com um toque.

Em cada unidade a página mostra a palavra forte e as ligações, e o dono imita a música da frase: o ritmo, a entonação, a emoção. O shadowing treina o som. As palavras da cena continuam sendo as dele, e por isso a voz modelo toca só no ensaio.

A página abre a sessão pelos termos e padrões em que ele mais errou nas últimas gravações, tirados do registro.

### Os cinco padrões de pronúncia

Cada tentativa do ensaio treina e registra um destes padrões:

| Padrão | O que é | Exemplo das gravações dele | Medida |
|---|---|---|---|
| Sentence stress | A palavra forte da frase mais alta e mais longa que as vizinhas | Ainda sem medida nas gravações dele | `enfase_pct` |
| Final consonants | A consoante do fim da palavra, dita até o fim | "lib" entendido como "lip"; "slop" como "slot" | `termos` |
| Vowel precision | A vogal certa, curta ou longa | "seam" como "sin"; "guess" como "gas"; "callers" como "colors" | `termos` |
| Grammatical endings | O "s" do verbo e do plural, o "ed" do passado | "files has changed"; verbo sem "s" | `gramatica` |
| Pitch variation | A voz sobe e desce; pergunta e afirmação soam diferentes | Faixa de 5,8 semitons no gancho da parte 1 contra 7,0 na parte inteira | `tom_hz`, `tom_faixa_st` |

### Os exercícios

| Exercício | Como é | Treina | Tempo |
|---|---|---|---|
| A Termos do dia | Os 5 a 8 termos difíceis da parte, em pares que confundem, devagar e depois na frase; a página mostra o que entendeu | Final consonants, vowel precision | 5 min |
| B Shadowing das âncoras | Cada âncora por unidade: frase, trecho, três palavras, palavra; falar junto 2 vezes e sozinho 1 vez | Sentence stress, pitch variation, ligações | 5 min |
| C Primeiro em português | A cena em 30 s em português, depois em inglês, sem ler | Personalidade | 5 min |
| D Cena inteira sem parar | Cada cena uma vez do começo ao fim; errou, segue | Fluência | 10 min |
| E Gancho de pé | A primeira frase do vídeo, de pé, um tom acima, 3 vezes | Energia da abertura | 2 min |
| F Um minuto por dia | Em todo dia sem vídeo: 60 a 90 s em inglês, sem roteiro, uma tomada | Constância | 10 min |

Toda tentativa vira uma linha do registro, com a unidade e o padrão treinados.

## 4 Gravação

Padrão do OBS: 1920×1080, 30 quadros, sem reescala, qualidade constante (CQP de 16 a 18), um arquivo por tomada, microfone em faixa própria. A página de ensaio fica fechada. O mapa em passos está aberto na primeira cena.

O dono grava a cena inteira e avança o mapa pela tecla enquanto fala. Errou no meio: recomeça a cena, nunca a frase. Cada tomada tem uma **intenção**, anunciada por `cena` e gravada no registro:

1. **segura**: as âncoras como estão no mapa de fala;
2. **conversacional**: como ele contaria a um amigo;
3. **expressiva**: ele testa uma coisa nova, uma piada, um gesto, mais energia.

Depois de cada tomada, `cena` roda no PC e responde em verde ou vermelho:

- a frase âncora e a ponte foram ditas;
- cada termo difícil foi entendido;
- a câmera seguiu viva e a tela é a esperada;
- o microfone só tem a voz dele;
- na 3ª tomada, manda seguir, e a cena vai para `regravar.md` se nenhuma ficou verde.

No fim da sessão, `inventario` compara o gravado com o roteiro e lista as cenas que faltam.

## 5 Takes

As 3 regras do dono, que `checar` confere:

1. a tela só troca (do mapa para o terminal ou outra janela) quando o roteiro pede;
2. toda frase do roteiro que foi gravada está no corte;
3. o corte espera o dono concluir a frase: 0,30 s de folga depois da última palavra.

`candidatas` acha todas as tentativas de cada cena (ou de cada frase, quando a cena foi gravada em pedaços), `medir` mede cada uma e `folhas` monta uma folha por cena ou frase, com os quadros e as medidas lado a lado.

**Quem garimpa.** O Gemini 4 Neon, com o contexto completo. `assistir` manda a ele os recortes de cada cena ou frase com o roteiro, o mapa, as notas de edição, as 3 regras e um trecho da edição de referência. Ele vê e ouve cada tentativa, escolhe a letra e escreve o motivo. O dono decidiu isso na votação às cegas de 15/12: em 10 frases, a escolha do Neon foi a dele em 7; a do Astra pelas folhas, em 2; e a do Astra com vídeo, em 3 das 5 em que rodou (`/home/factory/video-dados/gemini-teste/votos-dono-1512.md`).

**Emenda.** Quando nenhuma tentativa serve inteira, a escolha junta trechos de tentativas diferentes: o final bem falado de uma com a segunda metade de outra. A emenda é a exceção e segue as 3 regras: cada trecho termina com a palavra inteira, a junção cai numa pausa, e os dois trechos mostram a mesma tela. `checar` mede isso em cada emenda, e o painel conta as emendas por parte.

**O worker da etapa** roda os comandos, grava cada escolha no registro e abre a folha de toda frase em que `checar` acusa a resposta do Neon: letra que não existe, trecho fora da tentativa, frase do roteiro incompleta, emenda fora de pausa. `checar` também reprova frase sem pedido respondido e número sem origem no registro.

`regravar.md` lista as cenas sem tomada verde e até 3 momentos da parte que ganham com mais personalidade.

## 6 Edição

Só os originais, numa única compressão: libx264 `slow`, CRF 14, `tune film`, AAC 320k, voz em -14 LUFS. `montar` lê a lista de cortes e o padrão de edição; mudar o estilo é mudar o padrão. O editor é o Claude Fable.

A edição deixa o vídeo denso: saem os falsos começos e as tomadas repetidas, e a definição que o dono repetiu fica uma vez só.

## 7 Revisão

São três níveis, nesta ordem. Cada comentário, de qualquer nível, é uma linha do registro.

1. **Automática.** `conferir` transcreve o vídeo pronto de volta e reprova: legenda diferente da fala, anúncio de tomada que sobrou, quadro parado ou preto, volume fora do alvo e qualquer regra de [`estilo.md`](estilo.md) quebrada.
2. **Por IA.** `assistir` manda o vídeo a um modelo que vê e ouve, com o roteiro, o guia de estilo e os comentários que o dono já fez em partes anteriores, e o modelo comenta por minutagem. O editor resolve cada comentário ou recusa com motivo.
3. **Do dono.** Ele recebe uma página com o vídeo e comenta por minutagem, em até 2 rodadas.

**Quem revisa por IA.** Nas primeiras partes, o Astra, o Gemini 4 Neon e o Fable reveem o mesmo vídeo, e o registro compara os comentários de cada um com os do dono. Fica como revisor o que mais antecipa o que o dono aponta.

## 8 Publicação

`publicar` envia pela API do YouTube e sempre declara a privacidade, porque a API publica como público quando o campo falta. A publicação sobe uma escada de dois degraus:

1. **O dono libera.** O vídeo sobe como não listado; o dono confere o link e torna público.
2. **Agendado.** O vídeo sobe privado com data e hora de publicação (`publishAt`) e sai sozinho.

O processo começa no degrau 1. O dono passa ao degrau 2 quando as publicações saírem sem erro e as checagens cobrirem o que ele confere à mão. Um erro achado depois de público volta ao degrau 1.

## 9 Retro da parte

A retro faz a revisão do dono valer para as próximas partes: cada comentário dele vira uma regra em `estilo.md`, uma checagem em `conferir` ou um item do pedido do revisor por IA. O painel conta os comentários que se repetem de uma parte para outra, e a meta é zero.

A retro também propõe uma mudança para a parte seguinte, com a medida que vai julgá-la.

## Testes A/B

Comparação em paralelo custa tokens e horas. Ela vale no começo, enquanto o processo se forma, e quando algo grande muda, como um modelo novo. Decidido o teste, o processo segue por um caminho só.

| Teste aberto | Lados | O que decide |
|---|---|---|
| Jeito de gravar | Metade das cenas inteira, metade ponto a ponto, na próxima gravação | Minutos gravando por minuto pronto, recomeços, clareza |
| Como o garimpo recebe a gravação | Recortes por frase contra o bruto da cena inteira, que empataram em 7 a 7 na votação de 15/12 | Escolhas que o dono confirma, custo por parte e tentativas atribuídas à frase errada |
| Quem revisa por IA | Astra, Gemini 4 Neon e Fable | Quantos comentários do dono cada um antecipa |
| Intenção da tomada | Segura, conversacional, expressiva | Qual intenção vai para o corte, por cena |

Cada lado é marcado no campo `variante` do registro.

## Os comandos

`python -m scripts.video <comando>`, na raiz do home-repo. Cada comando lê e escreve na pasta da parte e grava as suas linhas no registro.

| Comando | O que faz |
|---|---|
| `voz` | Confere o roteiro contra o perfil de voz e a lista de termos difíceis |
| `cena` | Anuncia a intenção da tomada, confere a tomada no PC e conta as tomadas |
| `inventario` | Lista arquivos, duração e faixas, e o que falta contra o roteiro |
| `candidatas` | Acha todas as tentativas de cada cena ou frase |
| `medir` | As medidas de fala de um trecho, iguais em toda etapa |
| `folhas` | Uma folha por cena ou frase, com quadros e medidas lado a lado |
| `assistir` | Manda recortes ou o vídeo, com o contexto, a um modelo que vê e ouve pela API; grava a resposta e o custo no registro e para no teto de gasto |
| `registrar` | Grava uma decisão ou um comentário do agente no registro |
| `checar` | As 3 regras do dono, as emendas e a auditoria das escolhas; reprovado, a montagem não roda |
| `montar` | A montagem única, pela lista de cortes e pelo padrão de edição |
| `conferir` | Transcreve o vídeo pronto de volta e roda as checagens da edição |
| `publicar` | Envia ao YouTube no degrau em vigor, com capítulos, legenda e miniatura |
| `painel` | Escreve o painel de evolução a partir dos registros |

## Onde cada coisa roda

- **PC do dono:** gravação, `cena`, a cópia leve em 480p e `montar`, fora do horário de gravação. Os originais ficam lá.
- **VPS:** os agentes, que julgam pela cópia leve e pelas folhas; `assistir`, que envia a cópia leve; o registro e o painel.
- **Mac:** reserva de `montar`.

## Mudar o processo

Mudança aceita na retro é um commit neste arquivo, com a medida na mensagem.
