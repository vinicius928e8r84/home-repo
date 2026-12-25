# Um chief por frente, com um superior

Piloto de 1 dia. Nasce desligado: sem `python3 scripts/crew.py chefes ligar`, só há um chief e nada muda na rota dos avisos.

| Chief | Cuida de | Modelo | Fala com o dono |
|---|---|---|---|
| superior (`chief`) | dono, fábrica (home-repo) e o que toca duas frentes | Opus | sim, só ele |
| `chief-pm` | PerpetualMiner e o site dele | Sonnet | não |
| `chief-conteudo` | YouTube, X, outras redes e as redes do PerpetualMiner | Sonnet | não |

Ordens: [superior](superior.md), [PerpetualMiner](chief-pm.md), [Conteúdo](chief-conteudo.md).

## Quem decide o quê

| Assunto | Quem decide |
|---|---|
| Como fazer, quem faz, ordem do trabalho, qual teste, conserto | o chief da frente, sozinho |
| Merge de PR revisada e provada | o chief da frente, só enquanto valer uma liberação de merge do dono; sem ela, a PR pronta sobe ao superior |
| Contrato entre dois workers da mesma frente | os dois workers, direto |
| Assunto que toca duas frentes, prioridade entre frentes, máquina disputada | o superior |
| Gasto, publicação, o que não tem volta, gosto, mudança de escopo | o dono, levado pelo superior com uma recomendação |

## O que muda na comunicação

1. **Cada frente recebe só o que é dela.** Todo worker tem um chefe só, gravado na abertura. Aviso, pergunta e fim de merge vão para a caixa desse chefe. Quem não tem marca vai pelo repositório; o resto é do superior. O código recusa ordem, resposta, fechamento e merge pedidos por outro chief.
2. **A mensagem do dono fura a fila.** Ela entra no passo seguinte do chief, mesmo no meio do trabalho. O pedido repassado a uma frente entra do mesmo jeito.
3. **Os workers falam direto entre si.** `crew.py tell <worker>` chega como `[colega ...]`, sem acordar o chief e sem valer como ordem. Entre máquinas diferentes, passa pelo servidor em até cerca de 1 minuto. Isto vale também com o piloto desligado.
4. **As frentes falam direto entre si.** `crew.py tell chief-conteudo` chega como `[frente chief-pm]`, sem passar pelo superior. É informação ou pedido, nunca ordem. Se a outra frente caiu, o recado vai ao superior e diz para quem era.

| De | Para | Como | Vale como |
|---|---|---|---|
| dono | superior | página ou terminal | ordem |
| superior | frente | `chefes repassar` (pedido do dono, com recibo) ou `tell chief-pm` | ordem |
| frente | superior | `tell chief`; `chefes recebi` e `chefes feito` | informação ou pergunta |
| frente | outra frente | `tell chief-conteudo` | informação ou pedido |
| frente | worker dela | `tell <worker>` | ordem |
| worker | chief dele | `tell chief`; o código entrega ao chief certo | informação |
| worker | outro worker | `tell <worker>` | informação |

## Como nenhuma mensagem do dono se perde

- A mensagem do dono vai sempre para o superior. O repasse copia o texto original do registro, com número (`R1`), destino e condição de pronto.
- A frente confirma com `chefes recebi`. Sem confirmação em 5 minutos, o superior é avisado com o texto inteiro.
- Se um chief de frente cai, a caixa dele volta para o superior sozinha, e o aviso da queda traz cada pedido aberto, mesmo os já confirmados.
- A mesma mensagem não vai inteira duas vezes: o segundo repasse exige `--texto` com a parte daquela frente.
- Com o piloto ligado, o vigia não para, mesmo sem worker aberto.
- `chefes desligar` devolve de uma vez os avisos ainda na caixa e lista os repasses abertos.

## Medidas do dia

| Medida | Hoje | Continua se |
|---|---|---|
| Mensagem do dono até entrar na conversa, metade das vezes | 286 s (104 mensagens, 24 e 25/12) | até 15 s |
| Mensagem do dono respondida, em 9 de cada 10 | não medido | até 60 s |
| Repasses sem confirmação em 5 minutos | não existe hoje | zero |
| Relatórios parados há mais de 1 hora | não medido | até 2 no dia |
| Ordem de chief errado que chegou a um worker | não medido | zero |
| Cota dos três chiefs por relatório tratado | medir no passo 1 | igual ou menor que a de um chief só |

Volta na hora se uma mensagem do dono se perder, uma ordem contrária estragar trabalho ou algo sair sem o sim dele.

## Ligar e voltar

`ligar` recusa enquanto a troca de conversa (passo 1) não estiver ligada e com 3 trocas medidas.

```
python3 scripts/crew.py chefes abrir chief-pm
python3 scripts/crew.py chefes abrir chief-conteudo
python3 scripts/crew.py chefes ligar
python3 scripts/crew.py chefes passar chief-conteudo <workers de conteúdo abertos no home-repo>
python3 scripts/crew.py chefes situacao
python3 scripts/crew.py chefes desligar
```
