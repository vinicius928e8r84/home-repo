# A retro da parte

A última das nove etapas de [`processo.md`](processo.md). Entra o registro da parte, com os comentários do dono; saem um destino para cada comentário, a retro curta e uma mudança para a parte seguinte.

## Todo comentário do dono vira regra escrita

O dono decidiu em 16/12: nenhum comentário dele pode se repetir, e documento não garante nada. O que garante é a checagem por código, provada por um mutante que reprova no CI.

Cada comentário da revisão vira uma regra em [`regras/`](regras/), com a frase dele, a data e a fonte, e ganha um destino:

- **trava por código**, sempre que dá para medir: uma linha na tabela do grupo dela, em [`travas/`](travas.md) (o índice lista os arquivos), com o erro que impede, a medida, o limiar de partida e o teste de mutante. É o destino a buscar primeiro;
- **só o olho ou o ouvido dele**, quando não dá para medir: a regra fica no registro como `so_ouvido`, com o motivo escrito, e o gosto é descrito em [`estilo.md`](estilo.md);
- **exercício do ensaio**, quando o erro vem da gravação.

Quando ele elogia uma animação, pede uma imagem por nome ou diz que uma fala fica, a entrada vai também para `roteiro/aprovado.json` ([`aprovado.md`](aprovado.md)).

**Na mesma rodada.** A regra é escrita antes de o comentário ser aplicado no vídeo. A trava `regra-com-trava` (#216) reprova no CI a regra sem trava e sem motivo (`scripts/video/test_regras.py`). A outra metade, a entrega com ponto do comentário sem regra no `conferir`, está a construir; enquanto ela não roda, o revisor confere ponto a ponto e reprova a entrega com ponto sem regra.

O painel conta os comentários que se repetem de uma parte para outra, e a meta é zero.

## O registro das regras do dono

Toda regra dele tem uma entrada em [`regras/`](regras/), no arquivo do grupo dela, ou, nas etapas antes da edição, em [`regras-antes-da-edicao.json`](regras-antes-da-edicao.json): o `id`, a `frase` dele, a `data`, a `fonte` e as `travas` que a garantem. Desde 17/12, a regra traz também a `etapa` do vídeo (`roteiro`, `prosodia`, `treino`, `teleprompter`, `mapa-tldraw`, `processo` ou `edicao`) e `vezes`, quantas vezes o dono disse a regra; sem os dois campos, vale `edicao` e uma vez. Etapa fora da lista ou `vezes` menor que 1 reprova no CI. Cada trava traz o `teste` de mutante que a prova, ou a `issue` enquanto está a construir. O teste de mutante estraga a entrada e exige que a trava reprove; o nome dele começa com `test_mutante_` e ele roda no CI da issue que constrói a trava; o CI reprova o teste citado que não existe.

O que o código não mede fica na regra como `so_ouvido`, com o motivo escrito. Hoje são três: se a mistura de mapa e motion ficou boa, quando o tempo de tela de uma animação passa a ser exagero, e se o motion novo das cinco etapas agrada.

Um comentário novo do dono vira, na mesma rodada, uma regra no registro e a linha da trava na tabela do grupo dela em [`travas/`](travas.md). Quando o dono confirma um número, ele entra em [`limiares.md`](limiares.md), o único lugar onde os números ficam. A regra sem trava e sem motivo reprova no CI (`regra-com-trava`, #216).

## A retro é curta

Três números da parte ao lado dos da anterior: o tempo do dono por minuto pronto, os comentários dele e o custo. Junto vai a prosódia média da gravação. E três listas: o que entra, o que sai e o que testar.

A retro de um comentário do dono traz mais três números: quantos pontos viraram trava por código, quantos viraram só regra de estilo e quantos ficam só com o olho e o ouvido dele. O alvo é o máximo no primeiro.

## Os números da volta

Desde a retro da parte 2 (19/12), cada volta mede também, por comando:

- **a gravação**, com `observar gravacao`: tomadas por frase, % de tomadas usáveis, minutos gravados por minuto do vídeo final e tropeços por minuto;
- **o ciclo**, com `observar ciclo`: das notas do dono à versão seguinte à vista dele, por etapa, e as 3 maiores esperas. O alvo é de 1 a 2 horas.

A tabela de cada versão fica em `docs/video/ciclos/parte-N.json`, escrita pelo chief quando a versão chega ao dono. Os comandos estão em [`registro.md`](registro.md).

## Uma mudança por volta

Fora as travas novas, a parte seguinte muda uma coisa só, com a medida que vai julgá-la.
