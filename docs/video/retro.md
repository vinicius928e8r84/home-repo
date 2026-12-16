# A retro da parte

A última das nove etapas de [`processo.md`](processo.md). Entra o registro da parte, com os comentários do dono; saem um destino para cada comentário, a retro curta e uma mudança para a parte seguinte.

## Todo comentário do dono vira regra escrita

O dono decidiu em 16/12: nenhum comentário dele pode se repetir. Cada comentário da revisão ganha um destino:

- o código pode pegar: vira uma trava em [`travas.md`](travas.md), com o erro que impede, a medida, o limiar de partida e o teste de mutante, e ele não vê aquele erro de novo;
- é gosto: vira regra em [`estilo.md`](estilo.md);
- é fato sobre ele ou sobre o projeto: vai para a wiki;
- vem da gravação: vira exercício do ensaio.

Quando ele elogia uma animação, pede uma imagem por nome ou diz que uma fala fica, a entrada vai também para `roteiro/aprovado.json` ([`aprovado.md`](aprovado.md)).

**Na mesma rodada.** A regra é escrita antes de o comentário ser aplicado no vídeo. Cada ponto do arquivo de comentários ganha uma linha em `destinos.json`, na pasta da parte, com o destino, o arquivo e o identificador da regra. A entrega que aplica um comentário sem a regra gravada reprova: é a trava `feedback-com-destino` de [`travas.md`](travas.md). Enquanto ela não roda por código, o revisor confere ponto a ponto e reprova a entrega com ponto sem destino.

O painel conta os comentários que se repetem de uma parte para outra, e a meta é zero.

## A retro é curta

Três números da parte ao lado dos da anterior: o tempo do dono por minuto pronto, os comentários dele e o custo. Junto vai a prosódia média da gravação. E três listas: o que entra, o que sai e o que testar.

A retro de um comentário do dono traz mais três números: quantos pontos viraram trava por código, quantos viraram regra de estilo e quantos ficam só com o olho e o ouvido dele.

## Uma mudança por volta

Fora as travas novas, a parte seguinte muda uma coisa só, com a medida que vai julgá-la.
