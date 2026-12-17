# Travas antes da edição: o tldraw e o laço

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `quadro-tela-cheia` (#237) | O quadro do tldraw não enche a tela, e ele arrasta as bordas | Proporção de cada quadro do `.tldr`, peças dentro e fundo de uma cor | 16:9 com folga de 1% | Uma peça 10 px para fora do quadro: reprova |
| `paleta-do-mapa` (#237) | O mapa perde a força do motion (cor, fonte) | Cor, fonte e tamanho de cada peça contra a paleta aprovada | Toda peça na paleta | Uma peça com cor fora da paleta: reprova |
| `peca-do-mapa-tem-fala` (#237) | Uma peça do mapa não é citada na fala (as três da cena 12) | Trios de palavras de cada peça contra as falas, na ordem | Toda peça com fala | Uma peça sem fala: reprova |
| `comentario-de-roteiro-vira-candidata` (#238) | Um comentário do dono no roteiro fica na página e não vira regra | `python -m scripts.video.comentarios <sessão lavish>` grava cada comentário da sessão em `docs/video/regras-candidatas.json` com fonte (sessão, uid, hora) e etapa; `--conferir` acha o que ficou sem candidata | Todo comentário com candidata e fonte completa | Tirar a fonte de uma candidata: reprova |
| `roteiro-passa-antes-do-dono` (#238) | O roteiro vai ao dono com acusação que o código já pegava | `python -m scripts.video.portao <mapa_fala.json>` roda o `voz` (e a prosódia congelada) e dá o selo; a página de roteiro traz `data-voz-resultado` com `data-acusacoes` e `data-mapa-sha256`; o `votar` confere | Zero acusações e o sha256 do mapa checado | Página com acusação: o `votar` reprova |
| `rodadas-do-roteiro` (#238) | O roteiro passa de duas rodadas sem ninguém ver | Uma linha `rodada` por rodada no registro da parte (`video registrar`): parte, rodada, horas de saída e resposta, comentários; `python -m scripts.video.rodadas` mostra o painel | Até 2 rodadas, em ordem | Registrar a terceira rodada: reprova |
