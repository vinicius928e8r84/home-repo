# Travas da retro de 16/12: a legenda

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `legenda-uma-linha` (#214) | A legenda sai em duas linhas. Na v2, 126 dos 150 blocos têm duas | Cada bloco de fala do arquivo de legenda: quebra de linha dentro do bloco, e a largura do texto, medida com a fonte do padrão, contra a largura livre da tela | Zero blocos com quebra; nenhum bloco mais largo que 1.800 px (os 1.920 da tela menos as duas margens de 60) | Pôr uma quebra num bloco: reprova. Alongar um bloco além da largura: reprova |
