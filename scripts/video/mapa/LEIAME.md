# O mapa no tldraw: o estilo e o desenho

O padrão do mapa que o dono confirmou em 17/12 (decisão D90): o mapa de antes, maior e centrado, com uma cor por parte, as etiquetas arredondadas no próprio mapa, sem barra ao lado das partes e sem movimento novo.

- `estilo.json` é a fonte única: cores, recheios, fundo, tamanhos de letra e de traço, raio da etiqueta, a caixa do canto da câmera, a faixa da legenda e os mínimos das travas. Quem desenha ou confere um mapa lê daqui.
- `desenho.py` desenha uma cena a partir de um JSON (título, subtítulo e etiquetas de cada parte) e grava o `.tldr`, que abre no tldraw:

  ```
  python -m scripts.video.mapa.desenho scripts/video/mapa/exemplos/parte-1-cena-4.json /tmp/cena-4.tldr
  ```

- Cada peça leva em `meta` a parte, o papel (`titulo`, `sub`, `etiqueta`, `rotulo`) e o passo em que é revelada.
- `larguras.json` guarda a largura de cada rótulo medida no tldraw; um rótulo novo é estimado e o comando avisa.
- A etiqueta é um contorno fechado desenhado mais um texto, porque o retângulo do tldraw não aceita o raio do padrão.
