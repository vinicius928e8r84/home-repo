# Os comandos do vídeo

`python -m scripts.video <comando>`, na raiz do home-repo. Cada comando lê e escreve na pasta da parte e grava as suas linhas no registro.

| Comando | O que faz |
|---|---|
| `voz` | Confere o roteiro: tom de conversa, tamanho das frases, gramática, termos difíceis e o mapa de prosódia completo |
| `cena` | Confere o ambiente antes da sessão, anuncia a intenção da tomada, roda a checagem de 30 segundos no PC e conta as tomadas |
| `gravar` | As checagens da gravação, na VPS: `checar-antes` fala com o OBS do PC pelo obs-websocket e confere o teste de 10 s; `checar-tomada` roda a checagem de 30 s sobre o arquivo da tomada e grava a linha no registro |
| `inventario` | Carimba a sessão: arquivos, duração, sha256, uma linha por tentativa e o que falta contra o roteiro |
| `candidatas` | Acha todas as tentativas de cada cena ou frase |
| `medir` | As medidas de fala e de prosódia de um trecho, por script, iguais em toda etapa |
| `folhas` | Uma folha por cena ou frase, com quadros e medidas lado a lado |
| `assistir` | Manda recortes ou o vídeo, com o contexto, ao Gemini, pela assinatura do dono; grava a resposta e a cota gasta no registro |
| `decisao` | O que o garimpo não sabe vai para o dono: `decisao <pasta>` lista as perguntas abertas (itens abaixo do limiar da categoria sem decisão em `decisoes-do-dono.json`), reaproveita a decisão de outro vídeo com `--historico <pasta>` e `--gravar`, e dá o placar por categoria; o `montar tudo` lê `decisoes/<parte>/` na raiz |
| `registrar` | Grava uma decisão ou um comentário do agente no registro |
| `checar` | As 3 regras do dono, a cobertura, as folgas, as emendas, o desempate por prosódia e a auditoria das escolhas; reprovado, a montagem não roda |
| `montar` | A montagem única, pela lista de cortes e pelo padrão de edição |
| `conferir` | Transcreve o vídeo pronto de volta, roda as travas da edição e escreve o relatório de prosódia |
| `publicar` | Confere o arquivo e os textos, e envia ao YouTube no degrau em vigor, com capítulos, legenda e miniatura |
| `painel` | Escreve o painel de evolução a partir dos registros |
