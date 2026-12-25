# Os comandos do vídeo

`python -m scripts.video <comando>`, na raiz do home-repo. Cada comando lê e escreve na pasta da parte e grava as suas linhas no registro.

| Comando | O que faz |
|---|---|
| `voz` | Confere o roteiro: tom de conversa, tamanho das frases, gramática, termos difíceis e o mapa de prosódia completo |
| `escrita` | `python -m scripts.video escrita <arquivo> --tipo roteiro\|post\|pagina`: avisa onde o texto foge das regras de escrita do dono, com a frase, o porquê e uma versão melhor. O código primeiro, depois o revisor Neon, que compara com a spec e com os [padrões](padroes-de-copy.md); nunca barra ([`escrita.md`](escrita.md)) |
| `voz-hoje` | a voz do dono foi atualizada hoje? Mostra a data da última vez; sai com 1 se não for de hoje ([`escrita.md`](escrita.md#a-voz-está-atualizada-hoje)) |
| `comparar-revisores` | o mesmo texto com erros plantados para cada revisor: acertos, avisos falsos e tempo |
| `revisar-roteiro` | A página em que o dono lê o roteiro, anota qualquer trecho e aprova cena a cena; `--guardar` entrega as notas ao escritor ([`revisar-roteiro.md`](revisar-roteiro.md)) |
| `roteiro-mudou` | A página da versão nova: abre no que mudou, cada nota do dono ao lado do trecho novo ([`revisar-roteiro.md`](revisar-roteiro.md#a-versão-nova-só-o-que-mudou)) |
| `cena` | Confere o ambiente antes da sessão, anuncia a intenção da tomada, roda a checagem de 30 segundos no PC e conta as tomadas |
| `gravar` | As checagens da gravação, na VPS: `checar-antes` fala com o OBS do PC pelo obs-websocket e confere o teste de 10 s; `checar-tomada` roda a checagem de 30 s sobre o arquivo da tomada e grava a linha no registro; `checar-bloco` fecha o bloco: lista as frases sem tomada completa, avisa a tela errada de cada cena e escreve o `regravar.md` |
| `inventario` | Carimba a sessão: arquivos, duração, sha256, uma linha por tentativa e o que falta contra o roteiro |
| `alvos` | `python -m scripts.video.alvos prosodia.json [--propor ARQ] [--dificeis LISTA]`: reprova frase com candidato a alvo (consoante final, -ed, -s, forte) e sem `alvos` com um dos cinco padrões do dono; com `--dificeis` (a lista do `palavras_dificeis --saida`) reprova também a frase que diz uma palavra difícil sem alvo para ela; `--propor` grava alvos e ligações sugeridos (trava `alvos-de-pronuncia`) |
| `fatias` | `python -m scripts.video.fatias dados.json --mapa mapa_fala.json [--refazer-cortes] [--gravar [--sintetizar]]`: confere que toda frase do mapa (ou junção de frases seguidas do dados.json) tem áudio, tempo por palavra, as fatias 1 a 6 (palavra, trios, bloco, frase, fortes, três jeitos) e diz a cena que falta. A trava dos cortes mede por fora do gerador, com o Whisper da tomada (campo `whisper`): reprova o corte a mais de 40 ms da borda de uma palavra e o corte a menos de 25 dB abaixo da mediana da fala da tomada (RMS de 30 ms). `--refazer-cortes` põe o corte no ponto mais baixo do vão entre as palavras; `--gravar` põe o campo `fatias` (trava `treino-com-fatias`); com `--sintetizar`, a fatia sem vão limpo não é cortada: vira áudio próprio do edge-tts (mesma voz e velocidade do `dados.json`, em `voz/fatias/`, em cache por texto), conferido pela trava (começo e fim em silêncio, nenhuma palavra cortada) |
| `fatias_whisper` | `python -m scripts.video.fatias_whisper dados.json [--refazer]`: mede com o Whisper (4 GB, `nice 19`, 2 threads) o tempo de cada palavra de cada áudio modelo e dos áudios próprios das fatias, e grava no campo `whisper` (o dos áudios próprios, no `.json` ao lado). Só mede o que ainda não tem |
| `pagina_dificeis` | `python -m scripts.video.pagina_dificeis lista.json --mapa mapa_fala.json [--saida arq.html]`: a página de voto Lavish das palavras difíceis (uma palavra por vez, resumo no fim), no contrato de `docs/pagina-de-voto.md`; confira com `python -m scripts.video.votar` na URL que o Lavish serve |
| `palavras_dificeis` | `python -m scripts.video.palavras_dificeis`: a lista das palavras que ele erra (tentativas do treino, "Heard as" das dicas, gravações contra o texto esperado) e, com `--mapa`, reprova a palavra da lista sem item em `en.say` com `respell` e `saida_segura` (trava `palavra-que-erro-tem-dica`) |
| `candidatas` | Acha todas as tentativas de cada cena ou frase |
| `medir` | As medidas de fala e de prosódia de um trecho, por script, iguais em toda etapa |
| `folhas` | Uma folha por cena ou frase, com quadros e medidas lado a lado |
| `assistir` | Manda recortes ou o vídeo, com o contexto, ao Gemini, pela assinatura do dono; grava a resposta e a cota gasta no registro |
| `decisao` | O que o garimpo não sabe vai para o dono: `decisao <pasta>` lista as perguntas abertas (itens abaixo do limiar da categoria sem decisão em `decisoes-do-dono.json`), reaproveita a decisão de outro vídeo com `--historico <pasta>` e `--gravar`, e dá o placar por categoria; o `montar tudo` lê `decisoes/<parte>/` na raiz |
| `juntar` | `juntar <saída> <parte> <parte> --raiz PASTA [--rascunho]`: junta partes já montadas num vídeo só, com a música contínua em −14 LUFS, as legendas e a lista de cortes do vídeo inteiro. Não sobrescreve versão que existe. Recusa parte com lista de cortes vazia, incompleta ou de outra versão, parte com som mais de 2 quadros maior ou menor que o vídeo, e som pronto com pico acima do teto do `montar` (`pico_maximo`). O vídeo só ganha o nome final depois de tudo gravado. `--adianta-musica S` tira a emenda de uma pausa da música; `--timbre PARTE=AGUDO,GRAVE` ajusta a voz de uma parte, em dB acima de 6 kHz e abaixo de 110 Hz. As duas vêm desligadas |
| `registrar` | Grava uma decisão ou um comentário do agente no registro |
| `checar` | As 3 regras do dono, a cobertura, as folgas, as emendas, o desempate por prosódia e a auditoria das escolhas; reprovado, a montagem não roda |
| `montar` | A montagem única, pela lista de cortes e pelo padrão de edição |
| `nome-na-tela` | Lê a tela de uma gravação, uma vez, e diz onde aparece um nome da lista local; só avisa, e é pesado: rode pela fila ([`checks-que-avisam.md`](checks-que-avisam.md#nome-na-tela)) |
| `conferir` | Transcreve o vídeo pronto de volta, roda as travas da edição e escreve o relatório de prosódia |
| `publicar` | `checar`, `entrar`, `canal` e `enviar`: confere o pacote e envia ao YouTube como não listado, com capítulos, legenda e miniatura; o envio está desligado ([`publicar.md`](publicar.md)) |
| `painel` | Escreve o painel de evolução a partir dos registros |

## O tempo de cada etapa

`montar`, `juntar`, `conferir`, `revisar` e `entregar` gravam uma linha em `~/video-dados/log/etapas.jsonl` (`VIDEO_LOG_ETAPAS` troca o caminho). O `montar <parte> preparar` sai com a etapa `preparar`. Erro ao medir nunca derruba a etapa. Um `conferir` grava várias linhas: a dele e a de cada grupo que ele roda à parte, então não some as linhas dele como se fossem rodadas.

- Sempre: `inicio`, `fim`, `relogio_s`, `cpu_s`, `pico_filho_mb` (o maior processo sozinho), `pico_total_mb` (a etapa e todos os filhos juntos, olhados uma vez por segundo; pico mais curto que isso escapa) e `falha` (vazio quando deu certo).
- Etapa morta de fora, por falta de memória ou por sinal: a linha sai com `falha` igual a `morta sem avisar` e com os números da última olhada. Queda da máquina inteira não deixa linha.
- No `montar` que grava vídeo: `clipes_refeitos` (os que ficaram prontos, mesmo se o `montar` falhou depois) e `clipes_reusados`. `refeitos` conta blocos do final, não clipes.
- Dentro do `crew.py pesado`: `espera_s` e `pedido`. Etapas do mesmo pedido repetem a mesma espera: conte uma vez por `pedido`.
- `liberado_ao_dono`, no `entregar` que passou: a versão podia ir ao dono, não a hora em que ele a viu.
- `notas_do_dono`, no `revisar --notas`: a hora em que o arquivo das notas foi gravado.
