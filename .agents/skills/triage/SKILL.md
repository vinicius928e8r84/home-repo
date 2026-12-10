---
disable-model-invocation: true
name: triage
description: Dá a cada PR e issue aberta um estado, o próximo passo e quem cuida dele, e acha as PRs paradas.
---

# Triagem

Dê a cada PR e a cada issue aberta um **estado**, o **próximo passo** e o **dono do passo**: quem cuida dele agora. Uma PR cujo passo não tem dono agindo está **parada**, e achar as paradas é o trabalho principal da triagem.

Os nomes dos rótulos e os comandos do `gh` vêm do `docs/agents/issue-tracker.md` do Repo de trabalho (do `triage-labels.md`, quando ele existir); sem esses arquivos, valem os nomes canônicos daqui. Todo comentário que a triagem publica começa com esta linha:

```
> *Escrito por IA na triagem.*
```

## Chamada

Quem chama diz o que quer, em palavras soltas:

- Sem pedido, "o que está parado?" ou um aviso de PR do Vigia: a **volta das PRs**, abaixo.
- "Veja a #42": a triagem de uma issue, ou de uma PR fora da volta. O mesmo número pode ser issue ou PR (`docs/agents/issue-tracker.md`).
- "Mova a #42 para ready-for-agent": a troca direta.
- "O que um Worker pode pegar?": as issues em `ready-for-agent`.

## A volta das PRs

1. Rode, na raiz do home-repo, `python -m scripts.time_triagem`. Ele lista as PRs abertas de todo repo do `repos.json`, cada uma com o `estado` do Vigia (o mesmo do `time_cli.py board`), os checks que falharam com o link, o `autor` (o Worker do branch, e se ele já fechou) e os `revisores` (os Workers `--type review` abertos cujo `--done` cita `#<n> `). Um repo em `erros` não foi lido: diga isso no resultado em vez de supor que ele não tem PR.
2. Rode `python scripts/time_cli.py board` para as Decisões abertas e o estado de cada Worker.
3. Dê a cada PR o primeiro estado da tabela abaixo, de cima para baixo, cujo sinal bate.
4. Dê o passo de toda PR **parada**: o dono do passo é o Chief; ou é um Worker fechado, caído ou ocioso sem ter dado o passo; ou o passo é do Dono e a Decisão não foi registrada.
5. Responda com uma linha por PR, `repo#n · estado · próximo passo · quem · atualizada`, e as paradas primeiro, com o passo que você deu em cada uma. Ao Dono vai só o que muda para ele: as PRs em "espera o dono".

A volta termina quando toda PR aberta de todo repo lido tem a sua linha, e nenhuma parada ficou sem passo dado nesta volta: Worker aberto ou retomado, check rodado de novo, Decisão registrada ou merge feito.

| Estado | Sinal | Próximo passo | Quem cuida |
| --- | --- | --- | --- |
| espera o dono | uma Decisão aberta no board cita a PR | o Dono responde a Decisão | Dono |
| CI rodando | `estado` "espera CI" | esperar o check | GitHub |
| CI vermelho (o check) | `estado` "espera conserto do CI", ou o Registro da PR reprova por uma falta que não é de revisão nem de prova | consertar no branch e empurrar | o autor; se a falta é do registro de revisão (fora do formato), o revisor que o publicou |
| revisando | `estado` "espera revisão" e `revisores` não vazio | publicar o registro de revisão | o revisor |
| falta revisor | `estado` "espera revisão", sem revisor, e o Registro da PR reprova por não haver registro de revisão `CLEAN` deste head | abrir um revisor | Chief |
| falta prova em lote | revisão `CLEAN` no head, atenção ALTA, e a seção "Prova real" sem `PROVADO 100% REAL` com este head | juntar as PRs deste estado numa corrida de prova por máquina | Chief |
| pronta para mesclar | `estado` "pronta para merge" | mesclar | Chief, quando a regra de merge do Dono deixa; senão vira "espera o dono" |

### Ler o Registro da PR

O "espera revisão" se divide pelas faltas que o check "Registro da PR" escreve. Leia-as no log da execução que falhou, com o id do run tirado do link do check: `gh run view <id> -R <remote> --log-failed`. Cada falta é uma linha começando com `-`.

Um "Registro da PR" vermelho velho ao lado de um verde no mesmo head não é falta: rode a execução velha de novo (`gh run rerun <id> -R <remote>`), passo do Chief.

### O passo de cada dono

- **Chief, falta revisor**: `python scripts/time_cli.py spawn <repo> rev-<n> --type review` com um `--done` que cite `#<n> ` (o número seguido de espaço): é por ele que o Vigia e esta volta reconhecem o revisor.
- **Chief, falta prova em lote**: a prova segue as regras de prova do Dono na Wiki (`wiki/index.md`); uma corrida prova todas as PRs do lote naquela máquina.
- **Chief, pronta para mesclar**: a regra de quem mescla o quê está na Wiki (`wiki/index.md`). Merge que é do Dono vira Decisão: `python scripts/time_cli.py ask "<a PR e o que ela muda>" --recommend "<mesclar ou não, e por quê>" --para dono`.
- **Worker que não age**: aberto e parado, `python scripts/time_cli.py tell <nome> "<o passo>"`; caído, `python scripts/time_cli.py retomar <nome>`; fechado ou ausente, um Worker novo com o passo no `--request` e a PR no `--context`.

## Issues

Cada issue triada tem um rótulo de categoria e um de estado.

- Categoria: `bug` (algo quebrou) ou `enhancement` (algo novo ou melhor).
- Estado: `needs-triage` (falta avaliar), `needs-info` (espera resposta de quem pediu), `ready-for-agent` (pronta para uma Tarefa de Worker), `ready-for-human` (só o Dono faz: decisão, acesso, conta ou mão no aparelho), `wontfix` (não será feita).

Issue sem rótulo vai para `needs-triage`; de lá, para um dos outros quatro. `needs-info` volta a `needs-triage` quando a resposta chega. Dois rótulos de estado na mesma issue, ou uma troca que pula essa ordem: pergunte a quem chamou antes de mexer. Rótulo que ainda não existe no repo: `gh label create <nome>` antes de aplicar.

### Triar uma issue

1. **Contexto.** Leia a issue com os comentários e as notas de triagem anteriores, para não perguntar de novo o que já foi respondido. Leia o código com o glossário do repo, respeitando os ADRs da área. Faça duas buscas e diga onde procurou: o pedido **já existe** no código (pelo conceito, não pela frase do pedido)? Já foi **recusado** antes (`gh issue list --state closed --label wontfix --search "<conceito>"`)?
2. **Recomende** a categoria e o estado, com o motivo e o resumo do código que importa, e espere a resposta de quem chamou.
3. **Confira** o que a issue afirma: um bug se reproduz pelos passos dela, e um pedido ainda não está feito. A reprodução que pede código ou máquina vai para um Worker. Diga o que viu: confirmado (com o caminho no código), não confirmado, ou sem detalhe para conferir (sinal forte de `needs-info`).
4. **Aperte**, se o pedido ainda é vago: siga `.agents/skills/grill-with-docs/SKILL.md`, uma rodada por vez.
5. **Aplique**:
   - `ready-for-agent`: comente um brief de Worker, no formato de [AGENT-BRIEF.md](AGENT-BRIEF.md).
   - `ready-for-human`: o mesmo brief, dizendo por que um Worker não faz.
   - `needs-info`: comente as notas de triagem (modelo abaixo); se quem responde é o Dono, registre também as perguntas como Decisão (`time_cli.py ask --para dono`).
   - `wontfix`: feche com um comentário. Já feito: aponte onde vive no código. Recusado: dê o motivo que dura (escopo, limite técnico, escolha feita), não um "agora não".
   - `needs-triage`: só o rótulo, e um comentário se houve progresso.

### Troca direta

"Mova a #42 para X": confie em quem pediu. Diga o que vai fazer (rótulos, comentário, fechamento) e faça, sem rodada de perguntas. Indo para `ready-for-agent` sem rodada, pergunte se ele quer um brief de Worker.

### Notas de triagem

```markdown
## Notas de triagem

**O que já está assentado:**

- ponto 1

**O que ainda falta saber (@quem pediu):**

- pergunta 1
```

Ponha em "já está assentado" tudo o que a rodada resolveu. Cada pergunta é concreta e respondível; "mais detalhes, por favor" não é pergunta.
