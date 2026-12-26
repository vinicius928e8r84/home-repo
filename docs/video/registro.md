# Registro, medidas e painel

Tudo o que acontece na produção de um vídeo vira uma linha de um registro único. Os dados ficam no repositório privado `video-dados`, uma pasta por parte, só texto. Vídeo, áudio e imagem nunca entram nele, e a voz do dono nunca vai ao GitHub. Os vídeos ficam no PC do dono, e o repositório guarda `originais.json`, com nome, tamanho, duração e sha256 de cada arquivo. Os áudios do ensaio ficam na VPS, fora do git, numa lista do mesmo tipo. Em `roteiro/` ficam o mapa de fala e `prosodia.json`, o mapa de prosódia congelado.

```
video-dados/<serie>/parte-<n>/
  registro.jsonl   roteiro/   escolhas.json   lista-de-cortes.json   originais.json   retro.md
```

## A linha

Uma linha JSON por acontecimento, em `registro.jsonl`. O arquivo só cresce.

```json
{"quando": "2026-12-12T20:31:07-03:00", "serie": "software-factory", "parte": 2, "cena": 2,
 "etapa": "gravacao", "tipo": "tomada", "quem": "dono",
 "arquivo": "sf-v3 2026-12-12 20-30-11.mp4", "inicio_s": 4.2, "fim_s": 51.8,
 "tomada": 2, "intencao": "conversacional", "variante": "cena-inteira",
 "medidas": {"ppm": 152, "recomecos": 1, "clareza_pct": 4.1, "pausas_05": 3,
             "tom_hz": 128, "tom_faixa_st": 6.4, "enfase_pct": 60,
             "termos": {"callers": "colors"}},
 "prosodia": {"verde": 4, "amarela": 1, "vermelha": 1},
 "checagem": {"ancora": true, "camera": true, "tela": true, "som_do_treino": false},
 "ferramenta": "video 0.1.0"}
```

Campos de toda linha: `quando` (com fuso), `serie`, `parte`, `etapa`, `tipo`, `quem` e `ferramenta`. Os outros dependem do tipo.

| Etapa | Tipo | O que a linha guarda |
|---|---|---|
| `ensaio` | `tentativa` | exercício, `unidade` (palavra, três palavras, bloco, frase, palavras fortes, parágrafo), `jeito` da voz modelo (neutra, enfática, emotiva), `padrao` treinado, cena ou termo, `medidas`, `prosodia`, o que a máquina ouviu |
| `gravacao` | `ambiente`, `tomada`, `carimbo` | no ambiente, o teste de 10 s e o OBS; na tomada, arquivo, trecho, número da tomada, `intencao` (segura, conversacional, expressiva), `medidas`, `prosodia` (a cor de cada frase), `checagem` e os segundos que a checagem levou; no carimbo, a cobertura da sessão |
| `takes` | `candidata`, `escolha` | a tentativa e as medidas; na escolha, a letra ou a emenda (os trechos, em ordem), o motivo, quem julgou e o pedido que respondeu |
| `roteiro` | `rodada` | `rodada` (1 ou 2), `saiu` e `respondeu` (horas com fuso: quando o roteiro saiu para o dono e quando ele respondeu) e `comentarios` (quantos), `audio` (o áudio ou as notas do dono de onde a rodada nasce) e `contexto` (o que ele quer e o contexto que deu; a IA rascunha dali, não do zero). A terceira rodada da mesma parte não grava: `video registrar` reprova e manda fazer a retro. `python -m scripts.video.rodadas <pasta>` mostra rodadas, comentários e minutos de leitura |
| `edicao` | `decisao`, `versao` | o corte, o zoom, a peça revelada, a velocidade; na versão, o arquivo |
| `revisao` | `comentario` | `nivel` (automática, IA, dono), quem comentou, minutagem, texto, a versão que resolveu ou o motivo da recusa; `repetido`, quando o dono já tinha dito o mesmo numa parte anterior |
| `publicacao` | `envio`, `numeros` | link, título, miniatura, degrau; depois, os números do YouTube |
| `retro` | `mudanca`, `regra` | a mudança proposta, a medida que decide, o resultado; o `destino` de cada comentário do dono (trava, estilo ou exercício) e o que nasceu dele |
| qualquer | `sessao` | o worker, o modelo, as horas, os tokens (entrada, saída, cache lido, cache escrito), o custo estimado em US$ e R$ e, se houver, a fatia da cota de 7 dias; `horas` é o **tempo ativo de turno** (`minutos` do `metricas.jsonl`, de `crew_medida.Relogio`: só conta do pedido à última resposta), não as horas que o worker ficou aberto |
| qualquer | `presenca` | uma sessão do dono na etapa: as horas e de onde veio o horário (treino, originais da gravação) |
| qualquer | `pedido` | o que `assistir` mandou, a que modelo, por que caminho (assinatura ou API), a resposta crua, a cota gasta e o custo em dólar, que pela assinatura é zero |

`variante` marca o lado de um teste A/B (por exemplo `cena-inteira` contra `ponto-a-ponto`).

## As medidas de fala

`medir` calcula as mesmas medidas no ensaio, na gravação e no vídeo final, por script, sem modelo de IA. Medida que falha sai como `null` com o motivo em `erro`, e `checar` reprova a etapa.

| Medida | Campo | O que é | Alvo de partida |
|---|---|---|---|
| Clareza | `clareza_pct` | parte das palavras que o reconhecedor ouviu com menos de 50% de certeza | abaixo de 5% |
| Termos difíceis | `termos` | o que a máquina escreveu para cada termo da lista da parte; cobre final consonants e vowel precision | certo em 2 de 3 |
| Ritmo | `ppm` | palavras por minuto de fala | 150 a 165 |
| Recomeços | `recomecos` | voltas e repetições, por minuto | abaixo de 3 |
| Trecho limpo | `limpo_max`, `limpo_mediana` | palavras seguidas sem recomeçar | mediana acima de 15 |
| Pausas | `pausas_05`, `silencios_30` | pausas de 0,5 s ou mais; silêncios acima de 30 s | zero silêncio longo |
| Entonação | `tom_hz`, `tom_faixa_st` | altura da voz e a faixa dela, por cena; cobre pitch variation | gancho acima do resto |
| Ênfase | `enfase_pct` | parte das palavras fortes do mapa de prosódia que saíram mais altas, mais fortes e mais longas que as vizinhas; cobre sentence stress | a definir na primeira medição |
| Pausas no lugar | `pausas_no_lugar_pct` | parte das pausas que caíram entre os blocos do mapa | a definir na primeira medição |
| Fim da frase | `contorno_pct` | parte das frases em que a voz subiu ou desceu no fim como o mapa marca | a definir na primeira medição |
| Trocas | `trocas` | palavras do roteiro que a máquina ouviu como outra, por mil, separadas em consoante final, vogal e terminação | caindo a cada parte |
| Gramática | `gramatica` | erros conhecidos do dono, por mil palavras; cobre grammatical endings | caindo a cada parte |
| Custo | `min_por_min`, `tomada` | minutos gravando por minuto pronto; tomadas por cena | até 4; até 3 |

**Trocas e termos alinham tomada por tomada.** Cada arquivo passado ao `medir` é uma tomada, e as palavras dele são alinhadas sozinhas contra o roteiro inteiro: emendar as tomadas antes faria a repetição parecer palavra trocada ou a mais. Só conta como troca uma palavra do roteiro ouvida como uma outra; palavra que faltou, sobrou ou virou duas não entra. `trocas.n` soma as tomadas e `trocas.por_mil` divide pelo total de palavras ditas nelas (nulo se nenhuma palavra foi ouvida). Cada termo vale o que saiu na primeira tomada, na ordem dos arquivos, em que algo foi ouvido no lugar dele, mesmo que uma tomada depois o diga certo.

"Clareza" é o que uma máquina entendeu. Uma vez por parte o dono ouve 10 trechos de 5 s e marca "claro" ou "não claro"; a diferença entre o ouvido dele e a máquina fica no registro e corrige a leitura do painel.

## O painel

`painel` lê os registros de todas as partes e escreve uma página, com a parte nova ao lado da anterior. No alto ficam os três números da retro curta (o tempo do dono por minuto pronto, os comentários dele e o custo) e a prosódia média da gravação. O que ele mostra muda com a fase:

1. **Agora, as medidas de dentro:** o inglês (clareza, termos, os cinco padrões de pronúncia, a prosódia contra o mapa), a fluência (ritmo, recomeços, trecho limpo) e o custo (minutos gravando por minuto pronto, horas e tokens de agente por parte). Um gráfico por medida, um ponto por gravação e por minuto diário.
2. **Depois, as medidas de fora:** quando as de dentro virarem o padrão, entram inscritos, visualizações, retenção e receita de cada vídeo, lidos do YouTube.

O painel mostra também o laço da revisão (os comentários do dono por parte, o destino de cada um e quantos se repetiram, com meta de zero), a intenção de tomada que mais foi para o corte, as emendas por parte e o resultado de cada teste A/B, com a medida que o decidiu.

## Testes A/B

Comparação em paralelo custa tokens e horas. Ela vale no começo, enquanto o processo se forma, e quando algo grande muda, como um modelo novo. Decidido o teste, o processo segue por um caminho só.

| Teste aberto | Lados | O que decide |
|---|---|---|
| Jeito de gravar | Metade das cenas inteira, metade ponto a ponto, na próxima gravação | Minutos gravando por minuto pronto, recomeços, clareza |
| Como o garimpo recebe a gravação | Recortes por frase contra o bruto da cena inteira, que empataram em 7 a 7 na votação de 15/12 | Escolhas que o dono confirma, custo por parte e tentativas atribuídas à frase errada |
| Quem revisa por IA (adiado pelo dono em 16/12) | Astra, Gemini 4 Neon e Fable | Quantos comentários do dono cada um antecipa |
| Intenção da tomada | Segura, conversacional, expressiva | Qual intenção vai para o corte, por cena |

Cada lado é marcado no campo `variante` do registro.

## Tempo, tokens e custo por etapa

`python -m scripts.video observar` fecha a conta de cada parte. Os números principais são **tokens e horas**; o dinheiro é estimativa.

| Comando | O que faz |
|---|---|
| `observar sessoes <video-dados>` | Lê `state/crew/metricas.jsonl` e grava uma linha `sessao` por worker de vídeo no `registro.jsonl` da parte dele. Rodar de novo não repete (a chave é o worker e a hora de abertura). |
| `observar dono <parte> --etapa E --pontos arquivo.jsonl` ou `--originais originais.json` | Grava as linhas `presenca`: os horários da página de treino, ou as gravações do `inventario` (do nome do arquivo à duração). Pausa maior que 30 min separa duas sessões. |
| `observar painel <video-dados/serie> --saida painel.html` | Gera a página estática: por parte e por etapa, custo, tokens, horas de IA, horas do dono, comentários do dono, travas novas e a comparação com a parte anterior. Recusa o registro com sessão sem custo, sem etapa ou sem parte. |
| `observar gravacao <candidatas.json>... --final final.mp4` | Os números da gravação de uma parte, a partir da saída do `candidatas --saida` de cada sessão (rodado com `--arquivo`): tomadas por frase gravada, % de tomadas usáveis (completa e sem tropeço), minutos gravados por minuto do vídeo final e tropeços por minuto. Cada número sai com o alvo da parte seguinte (`ALVOS` em `scripts/video/observa/gravacao.py`) e a lista das frases sem tomada usável. |
| `observar ciclo docs/video/ciclos/parte-N.json --estado state/crew` | O tempo das notas do dono à versão seguinte, por etapa (fila do crew, espera do chief, implementação, revisão, conserto, parado sem relatório, e merge/render/conferir/entrega), lido do `events.jsonl`, e as 3 maiores esperas. O arquivo da parte diz, por versão, a hora das notas, a hora em que a versão ficou à vista do dono e os workers do caminho crítico. |
| `observar fluxo prs.json --estado state/crew` | Cada PR de vídeo no fluxo do dono (19/12): implementar → revisar → consertar → provar → consertar de novo → mesclar, com a fila do crew e a espera do chief entre elas, e os desvios marcados: segunda revisão, PR nova para o conserto, espera pelo chief de 15 min ou mais. `prs.json` é a saída de `gh pr list --state all --json number,title,headRefName,createdAt,mergedAt,state`. Os workers da PR saem do nome: o implementador é `home-<ramo>`, os revisores `home-rev<N>`, os consertos `home-fix<N>`. A prova do chief não tem evento próprio: o vão entre dois consertos conta como `provar`, e o fim, do último worker ao merge, como `provar e mesclar`. |

Qual worker é de qual parte e etapa está em `scripts/video/observa/atribuicoes.json`. Worker de vídeo que não está lá aparece no painel como "sem atribuição", e os que construíram a ferramenta ficam em "Fora das partes".

**Horas.** As horas de IA são tempo ativo de turno, não relógio de parede: um worker aberto por 3,3 h pode contar 0,43 h. A página de voto ainda não grava horário, então o tempo do dono nela não entra.

**Custo.** Pi grava custo zero (a assinatura), então o custo vem dos tokens de `metricas.jsonl` vezes o preço de lista por milhão de `scripts/video/observa/precos.json`. Opus e Sonnet pelo preço de lista; Fable pelo do Opus; `gpt-6.3-astra` sem preço (`preco: "desconhecido"`, nenhum número é inventado). O dólar vale R$ 5,70 (campo `cambio_brl`). Cache lido conta 10% e cache escrito 125% da entrada. O custo real do dono é a assinatura.

**Cota.** A cota de 7 dias vem de `state/crew/_cota.json`. Como não há leitura por sessão, a fatia é estimada: o percentual usado se reparte entre as sessões da janela pelo custo estimado de cada uma (só as do `claude-bridge`).

**A meta do painel:** custo por minuto pronto, horas por minuto pronto e comentários do dono caindo de uma parte para a seguinte. O minuto pronto vem da última linha `versao` com `duracao_s`.
