# A retro da parte

A última das nove etapas de [`processo.md`](processo.md). Entra o registro da parte, com os comentários do dono; saem um destino para cada comentário, a retro curta e uma mudança para a parte seguinte.

## Todo comentário do dono vira regra escrita

O dono decidiu em 16/12: nenhum comentário dele pode se repetir, e documento não garante nada. O que garante é a checagem por código, provada por um mutante que reprova no CI.

Cada comentário da revisão vira uma regra em [`regras.json`](regras.json), com a frase dele, a data e a fonte, e ganha um destino:

- **trava por código**, sempre que dá para medir: uma linha em [`travas.md`](travas.md), com o erro que impede, a medida, o limiar de partida e o teste de mutante. É o destino a buscar primeiro;
- **só o olho ou o ouvido dele**, quando não dá para medir: a regra fica no registro como `so_ouvido`, com o motivo escrito, e o gosto é descrito em [`estilo.md`](estilo.md);
- **exercício do ensaio**, quando o erro vem da gravação.

Quando ele elogia uma animação, pede uma imagem por nome ou diz que uma fala fica, a entrada vai também para `roteiro/aprovado.json` ([`aprovado.md`](aprovado.md)).

**Na mesma rodada.** A regra é escrita antes de o comentário ser aplicado no vídeo. A trava `regra-com-trava` reprova no CI a regra sem trava e sem motivo, e reprova no `conferir` a entrega com ponto do comentário sem regra. Enquanto ela não roda, o revisor confere ponto a ponto e reprova a entrega com ponto sem regra.

O painel conta os comentários que se repetem de uma parte para outra, e a meta é zero.

## A retro é curta

Três números da parte ao lado dos da anterior: o tempo do dono por minuto pronto, os comentários dele e o custo. Junto vai a prosódia média da gravação. E três listas: o que entra, o que sai e o que testar.

A retro de um comentário do dono traz mais três números: quantos pontos viraram trava por código, quantos viraram só regra de estilo e quantos ficam só com o olho e o ouvido dele. O alvo é o máximo no primeiro.

## Uma mudança por volta

Fora as travas novas, a parte seguinte muda uma coisa só, com a medida que vai julgá-la.
