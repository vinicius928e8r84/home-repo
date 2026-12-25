# Cortes curtos em pé

Os passos para tirar um corte 1080x1920 de um vídeo longo. Na `main` ainda são manuais: o `conferir` e o `publicar` do vídeo longo recusam o formato. A PR #539, em rascunho, traz um comando que faz os passos 1 e 2; quando ela entrar, esses dois passos passam a ser o comando. A issue #232 deixava os curtos para depois; o dono pediu os cortes em 25/12.

**Meta:** 1 corte por dia garantido. O que sobrar fica em estoque para os dias seguintes. O dono aprova o estoque em lote, numa página só, com um botão por corte, e não um pedido por dia. Nada sai sem o botão daquele corte.

| Passo | Entra | Sai | Pronto quando |
|---|---|---|---|
| 1 Escolher | O vídeo longo entregue e a `<video>-lista-de-cortes.md` | Início, fim, gancho (a primeira frase) e chamada (o que o corte pede no fim) | O trecho começa e termina em frase inteira e se entende sozinho |
| 2 Cortar | Os originais e o trecho escolhido | Um mp4 1080x1920 | As folgas são as do [`padrao-de-edicao.md`](padrao-de-edicao.md) e a legenda é refeita para o corte, não a do vídeo longo |
| 3 Conferir | O mp4 | A lista do que foi conferido e como | Quem fez olhou quadros do começo, meio e fim (legenda e rosto inteiros no quadro) e conferiu o som e as frases; o relatório diz que foi à mão |
| 4 Aprovar | O mp4 | O sim ou as notas do dono, para o lote | Ele viu cada corte do lote na página [`revisar`](revisar.md) e aprovou; nada é postado sem esse sim |
| 5 Registrar | O corte aprovado | Uma linha em `video-dados/<serie>/parte-<n>/cortes.jsonl`: arquivo, trecho, gancho, chamada, onde e quando saiu e as visualizações | A linha existe; as visualizações são completadas quando forem lidas |
