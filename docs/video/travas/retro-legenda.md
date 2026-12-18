# Travas da retro de 16/12: a legenda

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `legenda-uma-linha` (#214) | Legenda em duas linhas. Na v2, 126 dos 150 blocos têm duas | Cada bloco de fala do `.ass`: quebra de linha e largura do texto, na fonte do padrão, contra a largura livre da tela | Zero quebras; nenhum bloco acima de 1.100 px, o teto `legenda.largura_max` (era 1.800 e 1.480); 1,1 s na tela (0,8 s sem pausa) | Quebra num bloco reprova, com bloco e tempo; bloco largo, também (`test_mutante_legenda_em_uma_linha_dentro_da_largura_livre`) |
| `montar-legenda-teto-de-largura` (v5, itens 1 e 2) | Legenda de ponta a ponta no 0:01 e encostada na câmera do dono no 0:18 | Margens do estilo da legenda (`margens`), centradas na tela, em 1920 e em quadro vertical | Linha até 1.100 px, margens iguais; com o dono no canto a borda direita fica até 1.400 px; no vertical nunca enche a largura | `test_mutante_legenda_com_a_tela_toda_livre_respeita_o_teto` e `test_mutante_legenda_ao_lado_do_dono_nao_chega_na_camera` |
