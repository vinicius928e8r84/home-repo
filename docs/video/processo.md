# Processo de vídeo: da ideia ao YouTube

Fonte única de como um vídeo do dono é feito. Quem trabalha numa etapa lê a seção dela e segue; o porquê de cada escolha está em [`docs/adr/0003-processo-de-video.md`](../adr/0003-processo-de-video.md). O estilo da edição está em [`estilo.md`](estilo.md) e o registro, as medidas e o painel em [`registro.md`](registro.md).

A ferramenta `scripts/video/` é o contrato descrito aqui: um comando passa a existir quando o ticket dele fecha, e até lá a etapa é feita à mão seguindo a mesma entrada, saída e critério de pronto.

## As três regras-base

1. **Ensaiar e gravar são sessões separadas.** O ensaio repete à vontade e é onde o inglês melhora. A gravação só captura: a cena inteira, com as palavras do dono, em no máximo 3 tomadas.
2. **Uma ferramenta só.** Todo passo repetível é um comando de `scripts/video/`. O agente julga (qual tomada, que peça revelar) e registra o motivo; ele escreve código só dentro de `scripts/video/`, com teste.
3. **Checagem antes do dono.** Cada regra do dono é uma checagem que reprova sozinha. Um vídeo só chega a ele com todas as checagens verdes.

## As nove etapas

O alvo é o tempo do dono numa parte de 6 a 7 minutos: 2h45 no total.

| Etapa | Quem faz | Entra | Sai | Pronta quando | Alvo |
|---|---|---|---|---|---|
| 1 Ideia | O dono fala; a IA resume | Um áudio do dono de 5 a 10 min | `ideia.md`: a promessa em 1 frase, para quem é, de 5 a 8 cenas com 1 linha cada, a prova real que aparece | O dono aprova a promessa e a ordem | 15 min |
| 2 Roteiro e mapa | A IA escreve; `voz` confere a voz e os termos; o dono comenta | `ideia.md`, a transcrição do áudio, o perfil de voz, a lista de termos difíceis | O mapa de fala e o mapa no tldraw | O conferidor de voz dá zero problemas; cada termo difícil tem dica e saída segura; o dono aprova em até 2 rodadas | 45 min |
| 3 Ensaio | O dono; a página de treino ouve e registra | O mapa de fala | O registro do ensaio e os termos que ainda não saem | Cada cena saiu inteira uma vez, sem recomeçar; cada termo difícil foi entendido em 2 de 3 tentativas | 25 min |
| 4 Gravação | O dono; `cena` confere cada cena | O mapa de fala e o OBS no padrão | Um arquivo por tomada, o registro, a lista de cobertura | Toda cena tem uma tomada verde; nenhuma passou de 3 tomadas; a cobertura não acusa cena faltando | 45 min |
| 5 Takes | `candidatas`, `medir` e `folhas` preparam; a IA escolhe; `checar` aprova | Os arquivos e o registro da gravação | `escolhas.json` e `regravar.md` | As 3 regras do dono passam e toda folha foi aberta | 0 min |
| 6 Edição | `montar`, com `estilo.json`; a IA escreve só a lista de revelação | `escolhas.json`, `estilo.json`, o mapa | Vídeo 1080p, legenda, capítulos, relatório das checagens, rascunho de newsletter e artigo | `conferir` verde | 0 min |
| 7 Revisão | O dono assiste uma vez e comenta por minutagem | O vídeo com as checagens verdes | Os comentários e a versão final | O dono aprova, em até 2 rodadas | 20 min |
| 8 Publicação | `publicar` sobe como não listado; o dono libera | Vídeo, título, descrição com capítulos, legenda, miniatura | O link do YouTube | O dono abriu o link e tornou o vídeo público | 10 min |
| 9 Retro da parte | `painel` compara; a IA propõe uma mudança | O registro da parte | O painel e uma mudança para a parte seguinte | O dono leu e escolheu a mudança | 5 min |

Cada etapa é uma tarefa curta, com arquivo de entrada e de saída. Um worker faz uma etapa e fecha; nenhuma sessão atravessa etapas.

## 2 Roteiro e mapa

O mapa de fala tem, por cena, três **âncoras** e o que aparece na tela:

- a **frase âncora**, que carrega a cena;
- o **exemplo** do dono: um PR, um número, um erro que aconteceu;
- a **ponte** para a cena seguinte.

As âncoras saem do áudio da ideia, com as palavras do dono. O resto da cena ele diz na hora. Cada parte planta uma frase de efeito dele.

`voz` roda em todo roteiro contra o perfil de voz (`conteudo/voz-vinicius.md`, que é local e fica fora de commit). Cada termo da lista de termos difíceis ganha uma dica de pronúncia e uma **saída segura**: outra forma de dizer a mesma coisa ("the files that call it" no lugar de "callers").

Termo que quem assiste não conhece entra na lista de termos novos do roteiro, e vira cartão na edição.

## 3 Ensaio

| Exercício | Como é | Treina | Tempo |
|---|---|---|---|
| A Termos do dia | Os 5 a 8 termos difíceis da parte, em pares que confundem, devagar e depois na frase; a página mostra o que entendeu | Articulação | 5 min |
| B Shadowing das âncoras | Ouvir a voz modelo, falar junto 2 vezes, falar sozinho 1 vez | Ritmo e entonação | 5 min |
| C Primeiro em português | A cena em 30 s em português, depois em inglês, sem ler | Personalidade | 5 min |
| D Cena inteira sem parar | Cada cena uma vez do começo ao fim; errou, segue | Fluência | 10 min |
| E Gancho de pé | A primeira frase do vídeo, de pé, um tom acima, 3 vezes | Energia da abertura | 2 min |
| F Um minuto por dia | Nos dias sem vídeo: 60 a 90 s em inglês, sem roteiro, uma tomada | Constância | 10 min |

Toda tentativa vira uma linha do registro. A voz modelo toca só no ensaio.

## 4 Gravação

Padrão do OBS: 1920×1080, 30 quadros, sem reescala, qualidade constante (CQP de 16 a 18), um arquivo por tomada, microfone em faixa própria, mapa em tela cheia. A página de treino fica fechada.

O dono grava a cena inteira. Errou no meio: recomeça a cena, nunca a frase. Depois de cada cena, `cena` roda no PC e responde em verde ou vermelho:

- a frase âncora e a ponte foram ditas;
- cada termo difícil foi entendido;
- a câmera seguiu viva e a tela é a esperada;
- o microfone só tem a voz dele;
- na 3ª tomada, manda seguir, e a cena vai para `regravar.md`.

No fim da sessão, `inventario` compara o gravado com o roteiro e lista as cenas que faltam.

## 5 Takes

As 3 regras do dono, que `checar` confere:

1. o roteiro inteiro está coberto;
2. nenhuma troca de tela que o roteiro não pede;
3. nenhuma frase cortada antes de terminar.

`candidatas` acha todas as tentativas de cada cena (ou de cada frase, quando a cena foi gravada em pedaços), `medir` mede cada uma e `folhas` monta uma folha por cena ou frase, com os quadros e as medidas lado a lado. A IA abre cada folha, escolhe a letra e escreve o motivo. `checar` também reprova folha que o log da sessão não mostra aberta e número sem origem no registro.

## 6 Edição

Só os originais, numa única compressão: libx264 `slow`, CRF 14, `tune film`, AAC 320k, voz em -14 LUFS. `montar` lê a lista de cortes e o `estilo.json`; mudar o estilo é mudar esse arquivo.

`conferir` transcreve o vídeo pronto de volta e reprova: legenda diferente da fala, anúncio de tomada que sobrou, quadro parado ou preto, volume fora do alvo e qualquer regra de [`estilo.md`](estilo.md) quebrada.

## 7 Revisão

O dono recebe uma página com o vídeo e comenta por minutagem. São até 2 rodadas. Comentário que se repete vira regra em `estilo.md` ou checagem em `conferir`, para a parte seguinte.

## 8 Publicação

`publicar` envia pela API do YouTube sempre com `privacyStatus` "unlisted", porque a API publica como público quando o campo falta. O dono confere o link e torna público.

## Os comandos

`python -m scripts.video <comando>`, na raiz do home-repo. Cada comando lê e escreve na pasta da parte e grava as suas linhas no registro.

| Comando | O que faz |
|---|---|
| `voz` | Confere o roteiro contra o perfil de voz e a lista de termos difíceis |
| `cena` | A checagem depois de cada cena, no PC; conta as tomadas |
| `inventario` | Lista arquivos, duração e faixas, e o que falta contra o roteiro |
| `candidatas` | Acha todas as tentativas de cada cena ou frase |
| `medir` | As medidas de fala de um trecho, iguais em toda etapa |
| `folhas` | Uma folha por cena ou frase, com quadros e medidas lado a lado |
| `registrar` | Grava uma decisão do agente (escolha, motivo, folha lida) no registro |
| `checar` | As 3 regras do dono e a auditoria das folhas; reprovado, a montagem não roda |
| `montar` | A montagem única, pela lista de cortes e pelo `estilo.json` |
| `conferir` | Transcreve o vídeo pronto de volta e roda as checagens da edição |
| `publicar` | Envia ao YouTube como não listado, com capítulos, legenda e miniatura |
| `painel` | Escreve o painel de evolução a partir dos registros |

## Onde cada coisa roda

- **PC do dono:** gravação, `cena`, a cópia leve em 480p e `montar`, fora do horário de gravação. Os originais ficam lá.
- **VPS:** os agentes, que julgam pela cópia leve e pelas folhas; o registro e o painel.
- **Mac:** reserva de `montar`.

## Mudar o processo

A retro de cada parte propõe uma mudança, com a medida que vai julgá-la, marcada no campo `variante` do registro. Na retro seguinte a medida decide. Mudança aceita é um commit neste arquivo, com a medida na mensagem.
