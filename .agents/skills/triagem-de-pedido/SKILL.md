---
name: triagem-de-pedido
description: Decidir a rota de um pedido ou comentário do dono antes de construir qualquer coisa. Use antes de abrir um worker de implement, fix ou prototype, e para cada comentário do dono.
---

Todo pedido e todo comentário do dono passam por aqui antes de virar worker. O resultado é uma rota, dita em `crew.py spawn --triagem "<rota>: <por quê>"` (o `spawn` recusa sem ela e guarda a rota no livro `state/crew/_revisoes.json`).

Pergunte nesta ordem; a primeira que responder vale.

1. **Overthinking ou overengineering?** Rota `nao`: só registre o motivo. O `spawn` com `nao` não abre worker.
2. **Plano nebuloso?** Rota `grill`: grill-with-docs até o plano ficar claro.
3. **Grande demais para uma tarefa?** Rota `wayfinder`: quebre em tickets antes de construir.
4. **É gosto (como deve parecer ou soar)?** Rota `prototipo`: protótipo descartável e voto do dono.
5. **Vale para muitos casos ou para um só?** Para um só, rota `nota`: uma linha onde o assunto mora, sem código.
6. **Custo contra ganho, e uma trava dura daria alarme falso e engessaria?** Se sim, rota `nota` ou score experimental, nunca trava dura.
7. **Vale para muitos casos, o código consegue pegar e o alarme falso é raro?** Rota `trava`: checagem determinística com teste de mutante.
8. **Nada acima?** Rota `fazer`: é uma mudança comum; siga o fluxo implement, review, fix, prova, merge.

Escreva o motivo numa frase com o número ou o fato que decidiu, não uma opinião. Um comentário do dono só vira trava quando a rota for `trava`.
