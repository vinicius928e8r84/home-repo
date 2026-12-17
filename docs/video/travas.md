# As travas de cada etapa

Uma trava é uma checagem que roda por código, reprova sozinha, para a etapa e diz o conserto. O dono pediu em 16/12 travas em todas as etapas, com a prosódia como eixo (`/home/factory/video-dados/retro-respostas/checagens-video-1612.md`). O processo está em [`processo.md`](processo.md); aqui fica a lista do que cada comando confere.

A lista está dividida em um arquivo por grupo, em `docs/video/travas/`, para nenhum passar do teto de 20.000 bytes dos freios. Cada arquivo tem o mesmo valor: as travas dele valem como as dos outros. As regras do dono que as travas garantem ficam em `docs/video/regras/`, um arquivo por grupo, mais [`regras-antes-da-edicao.json`](regras-antes-da-edicao.json).

Onde registrar uma trava nova: a linha vai na tabela do grupo dela (o arquivo `retro-…` ou `antes-…` da lista; ou `montar.md` e `conferir.md` quando a trava já roda), e a regra do dono vai no arquivo de mesmo grupo em `docs/video/regras/`. Para achar o arquivo de uma trava, rode `grep -rn "\`nome-da-trava\`" docs/video/travas`.

- [`travas/geral.md`](travas/geral.md): O que vale para todas as travas e como uma trava nasce.
- [`travas/prosodia.md`](travas/prosodia.md): A prosódia, medida por script contra o mapa congelado.
- [`travas/roteiro.md`](travas/roteiro.md): Etapa 2, roteiro e mapa: o que o `voz` confere.
- [`travas/ensaio.md`](travas/ensaio.md): Etapa 3, a página de ensaio.
- [`travas/gravacao.md`](travas/gravacao.md): Etapa 4, gravação: `cena` e `inventario`.
- [`travas/takes.md`](travas/takes.md): Etapa 5, takes: `checar`.
- [`travas/edicao.md`](travas/edicao.md): Etapas 6 e 7, edição e revisão: o que `montar` e `conferir` conferem, e como rodar o `conferir`.
- [`travas/montar.md`](travas/montar.md): As travas do `montar` que já rodam, uma linha por trava.
- [`travas/conferir.md`](travas/conferir.md): As travas do `conferir` que já rodam, uma linha por trava.
- [`travas/publicacao.md`](travas/publicacao.md): Etapa 8, publicação: `publicar`.
- [`travas/retro.md`](travas/retro.md): As travas da retro de 16/12: o comentário do dono sobre a parte 1 v2, o estado e o que vale para todas.
- [`travas/retro-fala.md`](travas/retro-fala.md): Retro de 16/12, a fala e o corte: `nada-some`, `ultima-palavra`, `take-limpo`, `fala-solta-decidida`, `corte-seco`, `fim-de-take`.
- [`travas/retro-imagem.md`](travas/retro-imagem.md): Retro de 16/12, a imagem: `tela-parada`, `visual-da-mencao`, `animacao-aprovada`, `mapa-e-motion`, `fundo-unico`, `recorte-do-dono`, `revelacao-sem-fantasma`.
- [`travas/retro-legenda.md`](travas/retro-legenda.md): Retro de 16/12, a legenda: `legenda-uma-linha`.
- [`travas/retro-processo.md`](travas/retro-processo.md): Retro de 16/12, o processo: `material-presente`, `pagina-de-voto`, `decisao-do-dono`, `regra-com-trava`.
- [`travas/antes-da-edicao.md`](travas/antes-da-edicao.md): Antes da edição (garimpo de 17/12): o estado e a regra de todas as travas de roteiro, prosódia, treino, cola e mapa no tldraw.
- [`travas/antes-roteiro.md`](travas/antes-roteiro.md): Antes da edição, o roteiro: #233 (voz, termos fixos, pedido de roteiro) e #234 (termo explicado antes, sem repetição, um vídeo só).
- [`travas/antes-mapa-e-cola.md`](travas/antes-mapa-e-cola.md): Antes da edição, o mapa de fala e a cola: #236.
- [`travas/antes-treino.md`](travas/antes-treino.md): Antes da edição, o treino: #235.
- [`travas/antes-tldraw-e-laco.md`](travas/antes-tldraw-e-laco.md): Antes da edição, o tldraw (#237) e o laço do comentário à regra (#238).
