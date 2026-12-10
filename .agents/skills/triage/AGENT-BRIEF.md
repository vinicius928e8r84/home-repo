# Brief de Worker

O comentário que uma issue ou PR ganha ao ir para `ready-for-agent`. É o contrato da Tarefa: o corpo e a conversa da issue são contexto, o brief é o que vale. O Chief abre o Worker com a issue ou a PR no `--context`, e o Worker trabalha a partir dele.

Numa issue, o brief diz o que construir. Numa PR, diz o que falta fazer no diff que já existe: terminar, fechar lacunas, responder à revisão.

## Princípios

- **Dura mais que o código.** A issue pode esperar dias, e o código muda nesse meio-tempo. Descreva interfaces, tipos, contratos de comportamento, comandos e formatos de configuração pelo nome. Caminho de arquivo e número de linha envelhecem: fique com o nome do conceito.
- **Comportamento, não receita.** Diga o que o sistema faz ao final; o Worker explora o código e escolhe o como. Bom: "`time_cli.py board` mostra, por PR aberta, o próximo passo e quem cuida dele". Ruim: "acrescente um if na função de montar o quadro".
- **Critérios de aceite conferíveis.** Cada um se confere sozinho, com um comando ou uma leitura. Bom: "`python -m scripts.time_triagem` lista uma PR de repo sem Worker aberto". Ruim: "a triagem funciona".
- **Fronteira dita.** Diga o que fica de fora, para o Worker não alargar o pedido nem supor o vizinho.

## Modelo

```markdown
> *Escrito por IA na triagem.*

## Brief de Worker

**Categoria:** bug / enhancement
**Resumo:** uma linha com o que precisa acontecer

**Hoje:**
O que acontece agora. Num bug, o comportamento quebrado; num pedido, o que existe e sobre o que ele se apoia; numa PR, o estado do diff.

**Depois:**
O que acontece quando o trabalho acabar, com os casos de borda e os erros.

**Interfaces que mudam:**
- `NomeDoTipo` ou `comando`: o que muda e por quê

**Critérios de aceite:**
- [ ] critério conferível 1
- [ ] critério conferível 2

**Fora:**
- o que não muda nesta Tarefa
```

## Exemplo (PR)

```markdown
> *Escrito por IA na triagem.*

## Brief de Worker

**Categoria:** enhancement
**Resumo:** Terminar a coluna "Próximo passo" do `time_cli.py board` que a PR começou

**Hoje:**
A PR mostra, por PR aberta, o próximo passo e quem cuida dele, e o caso comum funciona. Faltam duas coisas: a PR de um repo sem Worker aberto não aparece, e a coluna nova não tem teste.

**Depois:**
Toda PR aberta de todo repo do `repos.json` tem a sua linha, com ou sem Worker aberto. Repo que o `gh` não leu aparece como não lido, sem linha inventada.

**Interfaces que mudam:**
- A lista de PRs do board vem dos repos do `repos.json`, não dos Workers abertos

**Critérios de aceite:**
- [ ] Uma PR de repo sem Worker aberto aparece no board com o próximo passo
- [ ] Um repo que o `gh` não leu aparece como não lido
- [ ] Um teste cobre os dois casos

**Fora:**
- Avisar o Chief de PR parada (outra Tarefa)
- Os nomes dos estados que a PR já definiu
```
