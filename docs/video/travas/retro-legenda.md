# Travas da retro de 16/12: a legenda

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `legenda-uma-linha` (#214) | Legenda em duas linhas. Na v2, 126 dos 150 blocos têm duas | Cada bloco de fala do `.ass`: quebra de linha e largura do texto, na fonte do padrão, contra a largura livre da tela | Zero quebras; nenhum bloco acima de 1.100 px, o teto `legenda.largura_max` (era 1.800 e 1.480); 1,1 s na tela (0,8 s sem pausa) | Quebra num bloco reprova, com bloco e tempo; bloco largo, também (`test_mutante_legenda_em_uma_linha_dentro_da_largura_livre`) |
| `legenda-tropecos` (#449) | Tropeço da fala que fica escrito na legenda (v3 inteira: 2:03, 5:13 e 6:13) | **Só avisa**, no `montar`, assim que a legenda sai: procura a lista de `montar/tropecos.py` na legenda emendada, porque a frase se divide entre dois blocos | Qualquer achado da lista (hesitação, "Cloud Code", "we've have", "want to every") | Os três da v3 avisam (`test_mutante_os_tres_tropecos_da_v3`); fala limpa passa |
