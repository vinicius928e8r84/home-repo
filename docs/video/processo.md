# Processo de vídeo: da ideia ao YouTube

Fonte única de como um vídeo do dono é feito. Quem trabalha numa etapa lê a seção dela e segue; o porquê de cada escolha está em [`docs/adr/0003-processo-de-video.md`](../adr/0003-processo-de-video.md). A voz, a prosódia e o ensaio estão em [`fala.md`](fala.md), o estilo da edição em [`estilo.md`](estilo.md), as travas de cada etapa em [`travas.md`](travas.md), o que o dono já aprovou e a edição seguinte não pode perder em [`aprovado.md`](aprovado.md), e o registro, as medidas e o painel em [`registro.md`](registro.md).

A ferramenta `scripts/video/` é o contrato descrito aqui: um comando passa a existir quando o ticket dele fecha, e até lá a etapa é feita à mão seguindo a mesma entrada, saída e critério de pronto.

O dono aprovou este processo em 15/12/2026. As respostas dele, sem cortes, estão em `/home/factory/video-dados/retro-respostas/respostas-1512.txt`. Em 16/12 ele pediu travas em todas as etapas, com a prosódia como eixo, e o Gemini pela assinatura, sem API paga (`/home/factory/video-dados/retro-respostas/checagens-video-1612.md`).

## O que o processo persegue

Nesta ordem: o dono **espontâneo** na câmera, com a personalidade dele; o **inglês** dele claro e fluente, com a **prosódia** de um nativo americano (a entonação, a palavra forte, a emoção), medido em toda etapa; e o vídeo pronto cada vez mais rápido, com a mesma cara.

## As quatro regras-base

1. **Ensaiar e gravar são sessões separadas.** O ensaio repete à vontade e é onde o inglês melhora. A gravação só captura: a cena inteira, com as palavras do dono, em no máximo 3 tomadas.
2. **Uma ferramenta só.** Todo passo repetível é um comando de `scripts/video/`. O agente julga (qual tomada, que peça revelar) e registra o motivo; ele escreve código só dentro de `scripts/video/`, com teste. Comando novo nasce por ticket.
3. **Trava em toda etapa.** Do roteiro à publicação, cada etapa tem checagens que reprovam sozinhas, param a etapa e dizem o conserto. A lista está em [`travas.md`](travas.md). Nada chega ao dono com erro que o código consegue achar.
4. **Medir é trabalho de script.** As travas de fala e de imagem rodam por código, na máquina, sem modelo de IA e sem custo por tomada. A IA entra onde há julgamento: propor o mapa de prosódia uma vez por roteiro, escolher os takes, editar.

## As nove etapas

O alvo é o tempo do dono numa parte de 6 a 7 minutos: 2h45 no total.

| Etapa | Quem faz | Entra | Sai | Pronta quando | Alvo |
|---|---|---|---|---|---|
| 1 Ideia | O dono fala; a IA resume | Um áudio do dono de 5 a 10 min | `ideia.md`: a promessa em 1 frase, para quem é, de 5 a 8 cenas com 1 linha cada, a prova real que aparece | O dono aprova a promessa e a ordem | 15 min |
| 2 Roteiro e mapa | Um worker escreve; `voz` confere; o dono comenta | `ideia.md`, a transcrição do áudio, o perfil de voz, a lista de termos difíceis | O mapa de fala, o mapa de prosódia e o mapa em passos no tldraw | `voz` dá zero problemas; toda frase escrita tem o mapa de prosódia completo; cada termo difícil tem dica e saída segura; cada cena do mapa abre em tela cheia; o dono aprova o roteiro e o mapa de prosódia em até 2 rodadas | 45 min |
| 3 Ensaio | O dono; a página de ensaio ouve e registra | O mapa de fala e o mapa de prosódia aprovado, com o áudio fatiado | O registro do ensaio e os termos que ainda não saem | Cada cena saiu inteira uma vez, sem recomeçar; cada termo difícil foi entendido em 2 de 3 tentativas | 25 min |
| 4 Gravação | O dono; `cena` confere o ambiente e cada tomada; `inventario` carimba a sessão | O mapa de fala, o mapa de prosódia, o mapa em passos e o OBS no padrão | Um arquivo por tomada, o registro, o carimbo da sessão | Toda cena tem uma tomada verde ou está em `regravar.md`; nenhuma passou de 3 tomadas; o carimbo não acusa cena faltando | 45 min |
| 5 Takes | `candidatas`, `medir` e `folhas` preparam; o Gemini 4 Neon escolhe, por `assistir`, pela assinatura do dono; `checar` aprova | Os arquivos e o registro da gravação | `escolhas.json` e `regravar.md` | As 3 regras do dono passam e toda cena ou frase tem uma escolha com motivo | 0 min |
| 6 Edição | `montar`, com o padrão de edição; o editor escreve só a lista de revelação | `escolhas.json`, o padrão, o mapa | Vídeo 1080p, legenda, capítulos, rascunho de newsletter e artigo | `montar` terminou sem violação das 3 regras | 0 min |
| 7 Revisão | `conferir`; o revisor por IA, quando houver um escolhido; depois o dono | O vídeo montado | Os comentários de cada nível, o relatório de prosódia e a versão final | `conferir` verde; o dono aprova em até 2 rodadas | 20 min |
| 8 Publicação | `publicar` envia; o dono libera, no degrau 1 | Vídeo, título, descrição com capítulos, legenda, miniatura | O link do YouTube | O vídeo está público | 10 min |
| 9 Retro da parte | `painel` compara; a IA propõe | O registro da parte, com os comentários do dono | O painel, a retro curta, um destino para cada comentário do dono e uma mudança para a parte seguinte | Cada comentário do dono virou regra com trava por código, ou com o motivo de não ter, na mesma rodada; o dono escolheu a mudança | 5 min |

Cada etapa é uma tarefa curta, com arquivo de entrada e de saída. Um worker faz uma etapa e fecha; nenhuma sessão atravessa etapas. O registro guarda as horas e os tokens de cada sessão, e o painel mostra o custo por parte.

## 2 Roteiro e mapa

O roteiro nasce do áudio da ideia, escrito por um worker só, em até 2 rodadas com o dono.

### O mapa de fala

Por cena, três **âncoras** e o que aparece na tela:

- a **frase âncora**, que carrega a cena;
- o **exemplo** do dono: um PR, um número, um erro que aconteceu;
- a **ponte** para a cena seguinte.

O resto da cena o dono diz na hora. As perguntas e as falas soltas que ele diz fora do roteiro são dele e ficam no vídeo: as que ele aprova entram em `soltas`, no `roteiro/aprovado.json` da parte ([`aprovado.md`](aprovado.md)).

### A voz e a prosódia

Ler `conteudo/voz-vinicius.md` vem antes (`spawn` recusa sem). O texto soa como o dono contando a um amigo. `voz` roda em todo roteiro e reprova o que soa a apresentação: fala sem pausa acima do p90 dele, forma sem contração, construção de texto escrito, erro de gramática.

Cada frase escrita tem um **mapa de prosódia**: a palavra forte, os blocos, a entonação, a emoção, as ligações e os termos difíceis, cada um com saída segura. Uma IA propõe o mapa, uma vez por roteiro, pela assinatura; `voz` confere por código que ele está completo; o dono aprova, e o mapa fica **congelado** em `roteiro/prosodia.json`. Daí em diante, toda trava de prosódia compara a fala gravada com esse arquivo, por script. O tom de conversa e o mapa de prosódia estão descritos em [`fala.md`](fala.md).

Termo que quem assiste não conhece entra na lista de termos novos do roteiro, e ganha explicação na edição.

### O mapa em passos

O mapa no tldraw é preparado para a gravação:

- cada cena é um quadro que enche a tela inteira, em 100%, com o fundo de uma cor só até a borda; o dono troca de cena com uma tecla, sem arrastar;
- dentro da cena, as peças entram uma a uma, na ordem da fala, cada uma numa tecla. Quem assiste acompanha o raciocínio junto com ele.

## 3 Ensaio

O ensaio é onde o inglês melhora. A página de ensaio toca a voz modelo com o áudio fatiado, em laço, da palavra sozinha à frase em três jeitos. Ela ouve o dono, mede cada tentativa contra o mapa de prosódia, pela mesma conta da gravação, e grava uma linha do registro por tentativa.

A página só abre quando toda frase tem as fatias geradas e conferidas. A voz modelo toca só no ensaio: na gravação, as palavras são as do dono. A única exceção é o teste da etapa 4.

O shadowing, os cinco padrões de pronúncia e os exercícios estão em [`fala.md`](fala.md).

## 4 Gravação

Padrão do OBS: 1920×1080, 30 quadros, sem reescala, qualidade constante (CQP de 16 a 18), um arquivo por tomada, microfone em faixa própria. A página de ensaio fica fechada, salvo no teste descrito abaixo. O mapa em passos está aberto na primeira cena.

**Antes da primeira tomada,** `cena` confere o ambiente (OBS, microfone, câmera, disco e nome do arquivo) e grava 10 s de teste, em que mede o ruído de fundo, o volume e o estouro do som.

O dono grava a cena inteira e avança o mapa pela tecla enquanto fala. Errou no meio: recomeça a cena, nunca a frase.

**O teste da próxima gravação.** O dono escolheu testar antes de adotar (decisão 1 do ADR). Nas cenas 9 a 12 da parte 2, metade das cenas é gravada do jeito novo, ensaiada antes e inteira, e a outra metade do jeito antigo, ponto a ponto, atrás da frase modelo. Só nessas cenas a página de ensaio fica aberta: a frase modelo toca antes de cada ponto, no fone, para o microfone seguir só com a voz do dono, e `cena` conta 3 tomadas por ponto. Cada tomada leva a `variante` no registro. A retro compara os dois lados, e o jeito que ganhar vira o padrão.

Cada tomada tem uma **intenção**, anunciada por `cena` e gravada no registro:

1. **segura**: as âncoras como estão no mapa de fala;
2. **conversacional**: como ele contaria a um amigo;
3. **expressiva**: ele testa uma coisa nova, uma piada, um gesto, mais energia.

### A checagem de 30 segundos

Depois de cada tomada, `cena` roda no PC e responde em até 30 s. É script, do começo ao fim: transcrição local (faster-whisper), alinhamento por palavra, e a altura, a energia e a duração de cada palavra (Praat, pela biblioteca parselmouth). Nenhum modelo de IA é chamado, e a tomada custa US$0.

Ela confere quatro coisas, detalhadas em [`travas.md`](travas.md): a **cobertura** (cada frase escrita tem uma tentativa completa); a **prosódia**, frase por frase, contra o mapa congelado, e cada frase sai verde, amarela ou vermelha; a **articulação** (termos difíceis, consoantes finais, vogais, terminações); e a **imagem e o som**.

A tomada é verde quando a cobertura, os termos difíceis, a imagem e o som passam. A prosódia não reprova a tomada: ela aponta as frases vermelhas para o dono regravar ainda no clima, e desempata a escolha na etapa de takes. Na 3ª tomada, `cena` manda seguir, e a cena vai para `regravar.md` se nenhuma ficou verde. As etapas 5 e 6 seguem com as cenas verdes; a parte só vai à revisão do dono com `regravar.md` sem cena faltando, ou com a cena cortada por ele.

Os limites de verde, amarelo e vermelho são valores de partida, acertados com o ouvido do dono na primeira gravação.

### O carimbo da gravação

No fim da sessão, `inventario` fecha a gravação: lista cada arquivo com duração, sha256 e onde está, e confirma a cópia; grava no registro uma linha por tentativa, com a frase, o tempo, a intenção anunciada e as medidas; e compara o gravado com o roteiro, para escrever a cobertura da sessão e a lista do que regravar.

## 5 Takes

As 3 regras do dono, que `checar` confere:

1. a tela só troca (do mapa para o terminal ou outra janela) quando o roteiro pede;
2. toda frase do roteiro que foi gravada está no corte;
3. o corte respeita a frase inteira: 0,15 s de folga antes da primeira palavra e 0,30 s depois da última, medidos no som.

`checar` confere também, pelo som e pelos tempos das palavras: toda frase tem escolha e nenhum trecho cai sobre outro; e a duração do trecho combina com o número de palavras, porque trecho longo demais esconde tentativa repetida.

`candidatas` acha todas as tentativas de cada cena (ou de cada frase, quando a cena foi gravada em pedaços) e de cada fala de `soltas`, `medir` mede cada uma e `folhas` monta uma folha por cena ou frase, com os quadros e as medidas lado a lado.

**Quem garimpa.** O Gemini 4 Neon, com o contexto completo, pela assinatura do dono. `assistir` manda a ele os recortes de cada cena ou frase com o roteiro, o mapa, as notas de edição, as 3 regras e um trecho da edição de referência. Ele vê e ouve cada tentativa, escolhe a letra e escreve o motivo. O dono decidiu isso na votação às cegas de 15/12: em 10 frases, a escolha do Neon foi a dele em 7, e a do Astra pelas folhas, sem som, em 2 (`/home/factory/video-dados/gemini-teste/votos-dono-1512.md`).

**Pela assinatura, sem API.** O teste de 15/12 rodou pela API paga. Em 16/12 o dono decidiu zero API: o Gemini é usado pela assinatura dele (Google AI Ultra). A pesquisa (`/home/factory/video-dados/gemini-assinatura/relatorio.md`) achou o caminho: o Antigravity CLI, chamado inteiro e sem janela (`agy -p`), sem copiar o token, o que os termos proíbem. O Gemini CLI deixou de usar a assinatura. Faltam o login do dono e um piloto que prove que o som do vídeo chega ao modelo. Se não chegar, o plano B é mandar pelo `agy` os quadros e a transcrição feita na máquina; julgar sem som foi o que perdeu a votação, e por isso o plano B só entra com o ok do dono. A API paga só com decisão dele, e só enquanto durar o saldo que já existe no OpenRouter.

**Antes de `assistir` existir,** o worker chama o Neon à mão, por esse mesmo caminho e com o mesmo contexto, e grava o pedido e a resposta no registro. O `pede.py` de `/home/factory/video-dados/gemini-teste/` é referência do pedido, não o caminho: chama a API paga. Sem caminho pela assinatura, a etapa para e a decisão vai ao dono. O worker nunca escolhe no lugar do Neon.

**Desempate por prosódia.** As medidas de prosódia de cada tentativa vão no pedido. Entre tentativas completas vale a de melhor prosódia, e o motivo cita a medida. A frase difícil, com muitas tentativas ou com emenda, é pedida duas vezes; se as duas respostas diferem, `checar` acusa a frase.

**Emenda.** Quando nenhuma tentativa serve inteira, a escolha junta trechos de tentativas diferentes: o final bem falado de uma com a segunda metade de outra. A emenda é a exceção. Ela passa nas 3 regras do dono e em mais três: cada trecho termina com a palavra inteira, a junção cai numa pausa, e os dois trechos mostram a mesma tela. `checar` mede isso em cada emenda, e o painel conta as emendas por parte.

**O worker da etapa não escolhe.** Ele roda os comandos e grava cada escolha no registro. Quando `checar` acusa a resposta do Neon (letra que não existe, trecho fora da tentativa, frase do roteiro incompleta, emenda fora de pausa, tentativa completa de prosódia melhor deixada de lado sem motivo, duas respostas diferentes), ele devolve a frase ao Neon com o motivo. Se a resposta nova também reprova, a frase vai ao dono, com as tentativas lado a lado, ou para `regravar.md`. A folha é apoio e auditoria: mostra quadros e medidas, sem som, e não decide escolha. `checar` também reprova frase sem pedido respondido e número sem origem no registro.

`regravar.md` lista as cenas sem tomada verde e até 3 momentos da parte que ganham com mais personalidade.

## 6 Edição

Só os originais, numa única compressão: libx264 `slow`, CRF 14, `tune film`, AAC 320k, voz em -14 LUFS. `montar` lê a lista de cortes e o padrão de edição; mudar o estilo é mudar o padrão. O editor é o Claude Fable.

A edição deixa o vídeo denso, como pede a regra 7 de [`estilo.md`](estilo.md).

**A edição nova parte do que já foi aprovado.** Antes de montar, o editor lê `roteiro/aprovado.json`: tudo o que está nele entra na edição, e o que faltar vira pergunta ao dono antes da entrega ([`aprovado.md`](aprovado.md)).

A prosódia segue até o vídeo pronto: a legenda destaca a palavra forte de cada frase, tirada do mapa de prosódia, e a aceleração preserva a altura da voz, sem achatar a entonação.

## 7 Revisão

São três níveis, nesta ordem. Cada comentário, de qualquer nível, é uma linha do registro.

1. **Automática.** `conferir` transcreve o vídeo pronto de volta e roda nele as travas da edição, listadas em [`travas.md`](travas.md), e cada regra de [`estilo.md`](estilo.md). Sai também o relatório de prosódia do vídeo: as palavras fortes acertadas, os trechos monótonos, as pausas, e os 10 trechos de 5 s que o dono ouve para calibrar a máquina.
2. **Por IA.** Um modelo que vê e ouve recebe o vídeo com o roteiro, o guia de estilo e os comentários que o dono já fez em partes anteriores, e comenta por minutagem. O editor resolve cada comentário ou recusa com motivo. **O revisor ainda não foi escolhido:** o dono adiou em 16/12 o teste entre Astra, Gemini 4 Neon e Fable. Até lá, o vídeo segue para o dono com o nível 1 verde.
3. **Do dono.** Ele recebe uma página com o vídeo e comenta por minutagem, em até 2 rodadas.

## 8 Publicação

Antes de enviar, `publicar` confere o arquivo final (resolução, compressão e duração) e o que vai com ele: título, descrição, capítulos que batem com as cenas, miniatura e legenda `.srt`. Ele envia pela API do YouTube e sempre declara a privacidade, porque a API publica como público quando o campo falta. A publicação sobe uma escada de dois degraus:

1. **O dono libera.** O vídeo sobe como não listado; o dono confere o link e torna público.
2. **Agendado.** O vídeo sobe privado com data e hora de publicação (`publishAt`) e sai sozinho.

O processo começa no degrau 1. O dono passa ao degrau 2 quando as publicações saírem sem erro e as checagens cobrirem o que ele confere à mão. Um erro achado depois de público volta ao degrau 1.

## 9 Retro da parte e o ciclo

Cada parte é uma volta do ciclo: as nove etapas e, no fim, a retro curta, que muda a parte seguinte. Como a retro é feita está em [`retro.md`](retro.md): todo comentário do dono vira regra com trava por código na mesma rodada, a retro traz três números, e a parte seguinte muda uma coisa só.

Comparar dois caminhos em paralelo vale só no começo, ou com um modelo novo. Os testes abertos estão em [`registro.md`](registro.md).

## Os comandos

`python -m scripts.video <comando>`, na raiz do home-repo. Cada comando lê e escreve na pasta da parte e grava as suas linhas no registro.

| Comando | O que faz |
|---|---|
| `voz` | Confere o roteiro: tom de conversa, tamanho das frases, gramática, termos difíceis e o mapa de prosódia completo |
| `cena` | Confere o ambiente antes da sessão, anuncia a intenção da tomada, roda a checagem de 30 segundos no PC e conta as tomadas |
| `inventario` | Carimba a sessão: arquivos, duração, sha256, uma linha por tentativa e o que falta contra o roteiro |
| `candidatas` | Acha todas as tentativas de cada cena ou frase |
| `medir` | As medidas de fala e de prosódia de um trecho, por script, iguais em toda etapa |
| `folhas` | Uma folha por cena ou frase, com quadros e medidas lado a lado |
| `assistir` | Manda recortes ou o vídeo, com o contexto, ao Gemini, pela assinatura do dono; grava a resposta e a cota gasta no registro |
| `registrar` | Grava uma decisão ou um comentário do agente no registro |
| `checar` | As 3 regras do dono, a cobertura, as folgas, as emendas, o desempate por prosódia e a auditoria das escolhas; reprovado, a montagem não roda |
| `montar` | A montagem única, pela lista de cortes e pelo padrão de edição |
| `conferir` | Transcreve o vídeo pronto de volta, roda as travas da edição e escreve o relatório de prosódia |
| `publicar` | Confere o arquivo e os textos, e envia ao YouTube no degrau em vigor, com capítulos, legenda e miniatura |
| `painel` | Escreve o painel de evolução a partir dos registros |

## Onde cada coisa roda

- **PC do dono:** gravação, `cena` com a transcrição e as medidas locais, a cópia leve em 480p e `montar`, fora do horário de gravação. Os originais ficam lá.
- **VPS:** os agentes, que julgam pela cópia leve e pelas folhas; o registro e o painel.
- **`assistir`** roda na VPS, onde o login da assinatura fica guardado.
- **Mac:** reserva de `montar`.

## Mudar o processo

Mudança aceita na retro é um commit neste arquivo, com a medida na mensagem.
