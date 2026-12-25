# Avisos do lado `conteudo`: o que pega e o que erra

Medido em 25/12 nas três versões de um roteiro de 26 cenas, como cada uma foi ao dono, com a spec daquela rodada e três sessões novas por versão. As perguntas foram ajustadas nas versões anteriores e congeladas num commit antes de rodar nas três. Quem as escreveu já tinha lido as notas dessas três, então a prova não é cega; ao modelo, as notas nunca foram.

**Certo** é o mesmo problema na mesma cena em que ele anotou ou aceitou a troca. **Falso** é aviso em cena que ele leu e deixou sem nota.

## As cinco perguntas congeladas

| Pergunta | Pegou | Falsos por roteiro | Destino |
|---|---|---|---|
| `p-qualquer-projeto` | a única nota desse tipo, em todas as rodadas | 1 a 2 | fica |
| `p-obvio` | uma troca que ele aceitou, em todas as rodadas; perdeu a única nota desse tipo | 0 a 1 | fica |
| `p-decisao` (a fala segue uma decisão tomada?) | nenhuma | 1 a 4 | virou a folha de decisões da [spec](spec-modelo.md) |
| `p-um-pedido` (dois pedidos cabem em um?) | nenhuma, e havia uma | 1 a 3 | saiu |
| `p-mostra` (dá para ver o resultado?) | nenhuma, e havia uma | 1 a 4 | saiu; quem mostra é o ensaio |

O Neon e o `claude-sonnet-5-5` deram o mesmo resultado nas notas: a pergunta decidiu, não o modelo.

## Só as duas que ficaram, no Neon e com `--antes`

| Pergunta | Pegou | Falsos por roteiro |
|---|---|---|
| `p-qualquer-projeto` | 1 de 1 nota, em 3 de 3 rodadas | 1 a 3, média 1,8 |
| `p-obvio` | 0 de 1 nota; 1 troca aceita, em 3 de 3 rodadas | 0 |

## O que isto não prova

- A escolha das duas foi feita olhando essas três versões, então a segunda tabela não é uma prova cega. A próxima é o próximo roteiro.
- Uma nota de cada tipo é pouco. No total, o lado pegou 1 das 9 notas dele: a maioria era decisão, que só a folha pega.
- O alarme falso mais comum é a ferramenta de uma linguagem só num pedido que ele aprovou assim. Por isso o lado só avisa.
