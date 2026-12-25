# O mapa no tldraw: o estilo, o desenho e as travas

O padrão do mapa que o dono confirmou em 17/12 (decisão D90): o mapa de antes, maior e centrado, com uma cor por parte, as etiquetas arredondadas no próprio mapa, sem barra ao lado das partes e sem movimento novo.

- `estilo.json` é a fonte única: cores (seis cores de parte, a sexta é `light-blue`), recheios, fundo, tamanhos de letra e de traço, raio da etiqueta, a caixa da câmera do rosto, a faixa da legenda e os mínimos das travas. Quem desenha ou confere um mapa lê daqui.
- `desenho.py` desenha uma cena a partir de um JSON (título, subtítulo e etiquetas de cada parte) e grava o `.tldr`, que abre no tldraw, e o `.css` ao lado:

  ```
  python -m scripts.video.mapa.desenho scripts/video/mapa/exemplos/padaria.json /tmp/padaria.tldr
  ```

- O desenho não usa o frame do tldraw. O frame tem a cor dele (12, 12, 12) e a tela do tldraw outra (16, 16, 17), e depois do Shift+1 ou do Shift+2 apareciam as duas. As peças ficam direto na página, na caixa de 1920 x 1080 a partir de (0, 0), e a página que mostra o mapa pinta a tela com o CSS de `desenho.css_da_tela()` (o arquivo `.css`).
- Sem frame, o Shift+1 ajusta o zoom às peças, e a coluna fica sob o rosto. Por isso o desenho põe quatro âncoras invisíveis (quadradas de `ancora.lado` px, opacidade 0, `meta.papel` = `ancora`) nos cantos da tela de 1920 x 1080: o zoom cai na tela inteira. As âncoras não são peças (`formas.pecas` as ignora). No tldraw aberto na tela a marca d'água da licença aparece; nas fotos e nos clipes ela não existe, porque saem do export do próprio tldraw. Com o Shift+2 depois de selecionar tudo, o contorno da seleção do tldraw aparece no quadro; tire a seleção (Esc) antes de gravar.
- A caixa da câmera (`canto_da_camera`) cobre o recorte real do dono na parte 1 v3: começa em (1168, 698), o p10 dos 82 recortes, e vai até o canto de baixo à direita. Os números do levantamento ficam em `recorte_do_dono`. `marca_dagua_do_tldraw` (1816, 1040 a 1916, 1076) é a única parte da caixa que `canto-da-camera-livre` ignora, porque é onde o tldraw aberto na tela desenha o aviso de licença; os quadros exportados não o têm.
- Cada peça leva em `meta` a parte, o papel (`titulo`, `sub`, `etiqueta`, `rotulo`), o passo em que é revelada e a caixa dela em px.
- A largura de cada rótulo é medida no tldraw: `larguras.json` leva a dos exemplos e `videos/serie/larguras.json`, na pasta pessoal, a da série (`desenho.larguras_medidas()` junta as duas). Um rótulo novo é estimado e o comando avisa. Nos exemplos, só as quatro larguras de `padaria-passos` foram medidas; as outras e as de `linhas` foram herdadas do rótulo que ocupava o mesmo lugar, para a geometria não mudar. Em `linhas` vai a linha mais larga de cada texto que quebra; sem ela, a caixa do texto vale a largura inteira da coluna.
- A etiqueta é um contorno fechado desenhado mais um texto, porque o retângulo do tldraw não aceita o raio do padrão.

## As travas

```
python -m scripts.video.mapa.travar MAPA.tldr [--falas CENA.json] [--quadro QUADRO.png [--passo N]]
```

Sai com 0 (aprovado), 1 (reprovado, uma linha por achado, com o conserto) ou 2 (não rodou).

- Sem mais nada, confere o desenho (`travas_desenho.py`): frame e peça para fora, peça embaixo da câmera, paleta, traço e letra, contraste, barra lateral, etiqueta arredondada e um nome novo por passo.
- `--falas` confere que toda peça com texto é falada, na ordem dos passos (`travas_fala.py`). O JSON é o da cena, com a lista `falas`.
- `--quadro` confere um PNG de 1920 x 1080 só com o mapa, sem o dono (`travas_quadro.py`, precisa de numpy e pillow): fundo do motion, uma cor de borda a borda, ocupação mínima e canto da câmera livre. Com `--passo N`, o quadro é o do passo N: nada das peças seguintes pode aparecer, e a ocupação não é cobrada.

A tabela das travas, com o limiar e o teste de mutante de cada uma, está em `docs/video/travas/antes-tldraw-e-laco.md`.

## As cenas de uma parte: do JSON ao clipe

Cada cena de mapa tem uma fonte em `videos/serie/mapas/<chave>.json`, na pasta pessoal (`scripts/pessoal.py`); sem a pasta, a montagem de uma cena com mapa para e diz o que falta. O exemplo é `exemplos/padaria-passos.json`. A fonte tem a lista `cenas` (os números das cenas que usam o mapa) e os `passos`, cada um com a deixa `na` (a fala que o revela, `@inicio` para o começo da cena ou `@fixo` para o que já está na tela), `depois`, `vez` e as `pecas` (`titulo`, `sub`, `texto`, `etiqueta`, `figura`, `seta`, `linha`). Dentro de um passo, cada peça com texto além da primeira abre um passo novo com a mesma deixa, 0,15 s depois: é o que a trava `um-passo-por-revelacao` pede.

Um mapa que já está no vídeo e foi desenhado fora desta ferramenta leva uma fonte só para o destaque da legenda, em `videos/serie/mapas/so-texto/` (não é desenhada nem passa pelas travas de mapa): `cenas` e, em `passos`, uma peça `texto` para cada texto que aparece na tela (título não entra), sem nada que a tela não mostre. A busca é por parte e cena: o nome do arquivo é `parte-N-cena-M.json`, com a parte tirada do `roteiro` do spec. `sem_destaque`, com o motivo por escrito, desliga o destaque daquela cena sem contar como fonte que falta.

```
python -m scripts.video.mapa.cena CENA.json SAIDA.tldr
python -m scripts.video.mapa.fotos TRABALHO CENA.json [CENA.json ...]
python -m scripts.video.mapa.clipes PARTE.json RAIZ TRABALHO/fotos SAIDA
```

- `cena` grava o `.tldr` no padrão, para conferir com o `travar`.
- `fotos` abre a página de `tldraw/` no Chromium (playwright, npm), mede no tldraw a largura dos textos que ainda não têm medida, guarda na pasta pessoal e exporta uma foto de 1920 x 1080 por passo (`00.png` é o mapa vazio) com o export de imagem do próprio tldraw (`toImageDataUrl`, `exportar.py`), sobre o fundo do padrão, com o `fotos.json` da cena. O aviso de licença do tldraw não entra no export, e nada o cobre, corta ou esconde: a licença não é tocada.
- `clipes` lê o corte da parte e grava um clipe por cena, em que cada passo entra em opacidade na hora da deixa (a mesma conta da revelação: `revelacao.adianto` e `revelacao.duracao` do padrão), sem movimento. O `mapas.json` que sai traz, por cena, a chave `mapa` (`arquivo`, `velocidade`, `ancoras`) para colar em `cenas` na configuração da parte.

Para provar que nenhum quadro de um clipe tem o aviso: `python -m scripts.video.mapa.sem_aviso CLIPE.mp4 [...]` (sai com 1 se achar). Ele procura em todo o quadro o recorte do aviso (`aviso-tldraw.png`, tirado dos quadros da v5) por correspondência de modelo, nota mínima 0,7; os clipes antigos da v5 reprovam em todos os quadros. Só acha o aviso no tamanho de 1 para 1, o de uma página de 1920 x 1080 sem zoom.

Fotos e clipes são trabalho pesado: rodam um por vez, com `systemd-run --user --scope -q -p MemoryMax=2G nice -n 19`.
