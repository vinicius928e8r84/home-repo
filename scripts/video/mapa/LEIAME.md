# O mapa no tldraw: o estilo, o desenho e as travas

O padrão do mapa que o dono confirmou em 17/12 (decisão D90): o mapa de antes, maior e centrado, com uma cor por parte, as etiquetas arredondadas no próprio mapa, sem barra ao lado das partes e sem movimento novo.

- `estilo.json` é a fonte única: cores (seis cores de parte, a sexta é `light-blue`), recheios, fundo, tamanhos de letra e de traço, raio da etiqueta, a caixa da câmera do rosto, a faixa da legenda e os mínimos das travas. Quem desenha ou confere um mapa lê daqui.
- `desenho.py` desenha uma cena a partir de um JSON (título, subtítulo e etiquetas de cada parte) e grava o `.tldr`, que abre no tldraw, e o `.css` ao lado:

  ```
  python -m scripts.video.mapa.desenho scripts/video/mapa/exemplos/parte-1-cena-4.json /tmp/cena-4.tldr
  ```

- O desenho não usa o frame do tldraw. O frame tem a cor dele (12, 12, 12) e a tela do tldraw outra (16, 16, 17), e depois do Shift+1 ou do Shift+2 apareciam as duas. As peças ficam direto na página, na caixa de 1920 x 1080 a partir de (0, 0), e a página que mostra o mapa pinta a tela com o CSS de `desenho.css_da_tela()` (o arquivo `.css`).
- Sem frame, o Shift+1 ajusta o zoom às peças, e a coluna fica sob o rosto. Por isso o desenho põe quatro âncoras invisíveis (quadradas de `ancora.lado` px, opacidade 0, `meta.papel` = `ancora`) nos cantos da tela de 1920 x 1080: o zoom cai na tela inteira. As âncoras não são peças (`formas.pecas` as ignora) e a marca d'água do tldraw fica à vista. Com o Shift+2 depois de selecionar tudo, o contorno da seleção do tldraw aparece no quadro; tire a seleção (Esc) antes de gravar.
- A caixa da câmera (`canto_da_camera`) cobre o recorte real do dono na parte 1 v3: começa em (1168, 698), o p10 dos 82 recortes, e vai até o canto de baixo à direita. Os números do levantamento ficam em `recorte_do_dono`. A marca d'água da licença do tldraw é mantida e cai dentro dessa caixa, coberta pelo rosto; `marca_dagua_do_tldraw` (1816, 1040 a 1916, 1076) é a única parte da caixa que `canto-da-camera-livre` ignora.
- Cada peça leva em `meta` a parte, o papel (`titulo`, `sub`, `etiqueta`, `rotulo`), o passo em que é revelada e a caixa dela em px.
- `larguras.json` guarda a largura de cada rótulo medida no tldraw; um rótulo novo é estimado e o comando avisa. Em `linhas` vai a linha mais larga de cada texto que quebra; sem ela, a caixa do texto vale a largura inteira da coluna.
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
