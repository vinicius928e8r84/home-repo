# Decisões do dono

Uma decisão por tela, no celular e no computador. O agente preenche um JSON; o HTML é um só (`scripts/decisoes/`).

## O que chega a ele

Medido até 24/12/2026: de 94 perguntas para o dono, o chief respondeu 36 sozinho. Em 158 falas dele sobre decisões, 39 avisavam que a resposta já tinha sido dada, 13 queriam saber o que ainda dependia dele, 12 cobravam o endereço da página e 8 diziam que o texto não estava claro.

1. **Só o que é dele**: gosto, dinheiro, publicar, o que não volta atrás e mudança de rumo. O resto o chief decide e conta depois.
2. **Uma pergunta, uma resposta.** Link, aviso e lista de perguntas não são decisão.
3. **Mostre a diferença.** Imagem, vídeo e texto se comparam lado a lado; número se mostra grande.
4. **Sempre recomende**, com o motivo em até 8 palavras.
5. **Diga o que acontece se der errado.**
6. **Não pergunte de novo.** Respondida sai da fila; dúvida nova é pergunta nova.

## Perguntar

`python scripts/crew.py ask --para dono --slide caminho.json --recommend "a opção recomendada" "a pergunta"`

| Campo | Regra |
|---|---|
| `pergunta` | até 12 palavras |
| `opcoes` | 2 ou 3, cada uma com `nome`; para comparar, todas com `imagem`, todas com `video` ou todas com `texto` |
| `recomendada`, `motivo` | o nome de uma opção; motivo em até 8 palavras |
| `se_errar` | dá para voltar atrás? |
| `visual` | `numeros`, `placar` ou `imagem`; dispensado quando as opções se comparam |
| `tipo`, `efeito` | `gasto`, `publicar`, `merge` ou `sem-volta`; cada opção leva `"aprova": true` (faz) ou `"nada": true` (não faz nada); não combina com `pagina` |
| `saber`, `prazo`, `trava`, `pagina` | opcionais |

Com `tipo`, só a opção `nada` vale com um toque; as outras pedem o segundo, na tela e no servidor. Pergunta sem slide: "Fazer o recomendado" também pede. Texto escrito e envio de página do Lavish nunca aprovam: chegam como comentário.

Tudo que aparece na tela vai entre aspas, até número. O comando recusa o que foge disso e diz o motivo. Arquivos são copiados para `state/crew/_decisoes/midia`.

## O recibo

Ele só vê o que o servidor confirmou:

| Na tela | Quando |
|---|---|
| **NÃO enviada** | está guardada no aparelho, e a página tenta de novo sozinha |
| **Salva** | está gravada em `state/crew/decisions.jsonl` |
| **Chief leu** | o aviso, com o código do recibo, entrou na conversa do chief, e ele falou depois |
| **Em andamento**, **Feita** | alguém rodou `crew.py decisoes D12 --andamento` ou `--feita` |

Trocar ou desfazer zera o recibo e avisa quem já tinha recebido a resposta.

## Anotar

"Anotar" é um interruptor (tecla A; Esc desliga). Ligado, a tela muda de cor, cada toque abre uma nota e os botões não votam. Tocar em outro lugar salva a nota e abre a próxima. O modo continua ao mudar de pergunta e ao recarregar.

Nota é comentário: não responde nem aprova. As da mesma pergunta chegam juntas, em um aviso só, depois de 20 s sem mudança. Nota mudada ou apagada depois do aviso gera outro.

## O fim

A última tela lista respostas e notas e tem o botão "Encerrar". Ele só confirma depois de o servidor gravar e então abre o endereço de `--volta`.

## Servir

`python scripts/crew.py decisoes --servir --origem https://<máquina>:<porta> --conversa <conversa.py> --volta https://<página dele>`

A página abre só em 127.0.0.1 e sai pela tailnet com `tailscale serve`, nunca por funnel. Com `--conversa`, só o dono responde; sem ela, quem abre a página pela tailnet responde, e o que pede segundo toque é recusado.

Limite: pergunta feita no PC ou no Mac chega só com o texto; o slide é criado nesta máquina.

