# Voz diária

Roda uma vez por dia, depois da coleta. Lê as revisões do dono (posts, roteiro, barra), as falas, os posts e a fala improvisada nos vídeos. Uma única chamada extrai regras e sugere ideias de post; o resultado é gravado na pasta privada `~/video-dados/persona`:

| Arquivo | O que tem |
| --- | --- |
| `voz/regras.md` | perfil de voz em quatro partes (vocabulário, estrutura, jeito de falar, como defende uma opinião), com exemplo, data e contagem |
| `voz/como-pensa.md` | decisões, princípios e aprendizados |
| `voz/atualizada.json` | última atualização boa da voz: horário, fontes usadas e total de regras alteradas |
| `voz/proposta-perfil.diff` | proposta semanal para o perfil |
| `autoconhecimento/observado.md` | anotações pessoais dele, com padrões |
| `ideias/banco.md`, `ideias/ranking.md` | banco de ideias (frase, palavras dele, data, fonte, formato; repetida conta como força) e a classificação dos posts por resultado |
| `ideias/da-voz.jsonl` | as ideias desta leitura, separadas do `ideias.jsonl` do coletor |

`python3 -m scripts.aprender.atualizada` diz se a voz está atualizada hoje (código de saída 0) ou não (1). Outro comando usa `certo, frase = atualizada.conferir()`. Uma rodada com trechos pendentes, falha ou `--sem` não conta como atualização.

`perfil.md` só muda com `python3 -m scripts.aprender aprovar`; `recusar` descarta a proposta.

Teto de 250 mil tokens por dia: ao chegar nele a rodada para, avisa o chief ; sobras entram na próxima rodada.

O serviço passa `--com-whatsapp` (o dono decidiu em 25/12): só as mensagens dele, depois dos filtros. Mensagem sensível sai com as próximas (janela de 10 minutos por conversa); nomes de `terceiros.txt` viram `[pessoa]`; na dúvida, fica fora. `--com-intimo` o serviço não passa: precisa de um sim próprio do dono.

As listas do filtro não ficam no repositório: vão em `sensiveis.json` na pasta privada, com as chaves `temas`, `sempre`, `conversa` (só WhatsApp e chief), `terceiro`, `encaminhada`, `diagnostico`, `reservado` (dinheiro e dado de outra pessoa; puxa as vizinhas, como o íntimo) e `nao_e_nome` (partes de nome da lista de terceiros que são palavras comuns), cada uma com expressões regulares.

Sem `terceiros.txt` ou `sensiveis.json` na pasta privada (ou com alguma dessas listas vazia) a rodada para antes de chamar o modelo. `--pasta` e `--perfil` dentro do repositório são recusados.

Tirar o `--com-whatsapp` mantém as entradas já gravadas: para isso, remova de `voz/regras.jsonl` e de `ideias/da-voz.jsonl` as entradas com prova de origem `zap`.

`python3 -m scripts.aprender seca --com-whatsapp` mostra, sem chamar modelo, quantos trechos iriam, quantos foram barrados e por quê, e a estimativa de tokens.

Conversas com agentes:

- sessão de worker que abriu dado do WhatsApp fica fora inteira, por regra, sem lista;
- da sessão do chief entra apenas texto digitado pelo dono, filtrado igual ao WhatsApp.

## Trava de commit

O gancho `.githooks/commit-msg` recusa, em branch que altera `scripts/aprender`, linha ou mensagem que repita trecho das conversas, nome de `terceiros.txt` ou termo da chave `das_conversas` de `sensiveis.json`. Onde a pasta privada existe, arquivo que falte (`sensiveis.json` com `das_conversas`, `terceiros.txt`, `bruto/whatsapp.jsonl`, `bruto/ia.jsonl`, `bruto/lavish.jsonl`) recusa o commit. Sem a pasta privada ou sem Python 3.11, o commit passa e o gancho avisa que não conferiu.

Para desligar só esta trava neste clone (religue com `--unset`):

```
git config aprender.travaVazamento false
```

## Desligar

Para interromper a rotina, execute:

```
rm -f ~/.config/systemd/user/coletor-diario.service.d/voz.conf && systemctl --user daemon-reload && systemctl --user stop voz-diaria.service
```

## Ligar

```
git -C ~/home-repo worktree add --detach ~/worktrees/home-repo-voz-rotina <commit revisado>
cp scripts/aprender/voz-diaria.service ~/.config/systemd/user/
install -D scripts/aprender/depois-da-coleta.conf ~/.config/systemd/user/coletor-diario.service.d/voz.conf
systemctl --user daemon-reload
```

## Página "Seu dia"

`python3 -m scripts.aprender.seu_dia montar` escreve em `persona/seu-dia/AAAA-MM-DD.json` até 3 posts em inglês com tradução (`ideias`) e até 3 propostas de regra (`aprendi`), sem tocar nas outras chaves do arquivo. O modelo tem teto de tokens próprio, separado da leitura diária. A rodada diária com `--com-wispr` chama o `montar` sozinha e avisa quando o dia fica sem ideia; a ideia mostrada num dia não volta no outro, e a que está nos dois bancos com o mesmo id entra uma vez só (descartada num, não volta pelo outro).

Pela D123, tudo dele pode virar ideia; o cartão diz quando ela veio de uma conversa dele no WhatsApp, com a data. A data da «Fonte» é a do registro de onde a ideia saiu. Saúde, dinheiro, cliente e assunto íntimo ficam fora por três travas (`fora_do_post.py` na entrada, o pedido ao modelo e o mesmo filtro na resposta): na dúvida, o assunto não vira post.

A página responde com `guardar <id>` (entra como rascunho na fila de `scripts.posts_x`, sem aprovar nem agendar), `descartar <id>`, `sim <id>` e `nao <id>`. Só o `sim` numa regra de voz muda o `perfil.md`.

## Ditados do Wispr

A opção `--com-wispr` acrescenta os arquivos `ficaram-*.jsonl` de `persona/wispr`. Antes de qualquer envio, `ditado.py` filtra de novo (padrões em `persona/ditado.json`) e ignora os ids de `apagados.txt`. O limite é de 3 lotes por dia, sob o teto de tokens da leitura. O resultado são regras propostas em "Seu dia", fora da proposta semanal do perfil. A cópia dos aparelhos roda antes, e aparelho desligado não interrompe nada.
