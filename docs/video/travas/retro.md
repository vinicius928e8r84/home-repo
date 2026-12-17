# Travas da retro de 16/12

O dono comentou a parte 1 v2 em 15 pontos (`/home/factory/video-dados/retro-respostas/feedback-dono-parte-1-v2-1612.md`) e pediu que nenhum deles possa acontecer de novo. A causa de cada ponto está em `/home/factory/video-dados/retro-respostas/retro-parte-1-v2-1612.md`.

**Estado: a `regra-com-trava` (#216) e a `legenda-uma-linha` (#214) rodam no CI e a `tela-parada` (#211), a `mapa-e-motion` (#217) e a `nada-some` (#209, experimental: imprime "reprovaria" e não muda o código de saída) rodam no `conferir`; as outras estão a construir.** As que leem o vídeo pronto entram no `conferir`. Cada uma tem uma issue, com o número ao lado do nome, e a prova é a parte 1 v2 reprovar nos pontos do comentário que a trava cobre. Até a issue fechar, quem edita confere a trava à mão e escreve no relatório como conferiu.

Todas rodam por código, sem modelo de IA. O registro das regras do dono, onde cada uma se liga a uma trava, está em [`retro.md`](../retro.md). As que leem `roteiro/aprovado.json` seguem o formato de [`aprovado.md`](../aprovado.md). Os limiares do dono estão confirmados e ficam em [`limiares.md`](../limiares.md); os outros números da tabela são valores de partida, medidos na v2 e no corte 3, e valem até o dono calibrar.
