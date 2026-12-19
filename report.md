# v7 da parte 1: relatório parcial (parado a pedido do chief; nada empurrado)

## Feito e com teste
- Folgas do corte (nota de "sobra de cara parada"): depois da última palavra 0,30 → 0,15 s, antes da primeira 0,15 → 0,10 s, emenda 0,10 s, pausa de fim de frase 0,25 s, rampa de saída do som 40 ms. Em `padrao.json`, docs e testes atualizados; testes novos do `conferir/bordas` com os números do padrão. Commit separado.
- Nota 48 (música para do nada, prioridade): causa achada. `musica/Deliberate-Thought.mp3` dura 177,46 s e o vídeo 397,4 s; `som._musica` preenchia o resto com zeros, então a música some em ~2:57 (o dono ouviu em 2:59). Correção: `audio.repetir` repete a faixa com fusão de 2 s. Testes em `test_musica_repetida.py`.

## Pela metade (commit "WIP", suíte com 2 falhas em `test_estilo_votado`)
- Legenda "caneta" (sublinhado azul que segue a palavra): `montar/caneta.py`, `ass._falas` gera um evento por palavra, `conferir/fala.py` junta eventos contíguos do mesmo bloco. `legenda.modo = "caneta"`. Tamanho/fonte/posição mantidos (46 px; tentei +2 px e quebrou 5 testes de largura, voltei). Falta renderizar e olhar quadros.
- Capítulo "assinatura no rodapé": `rodape.assinatura`, caixa fixa em (68, 800), 50 px, "01 / What it is" com traço azul; `etiqueta.modo = "assinatura"`. Falta: corrigir os 2 testes de `test_estilo_votado` (assumem o modo antigo "caixa"; usar `_padrao(etiqueta__modo="caixa")`), e provar nos quadros que a caixa nunca toca legenda, câmera ou mapa (a verificação do protótipo `prototipo_astra/posicoes.py` serve de modelo).
- Som: `audio.gerar_papel` no lugar do whoosh na troca de cena (`som.efeito_de_cena = "papel"`, `papel_pico` 0,07 a calibrar contra o protótipo). **Lápis na entrada de peça do mapa: não feito** (precisa das horas de entrada das peças em `motion_plano`); mix a -14 LUFS já é o `lufs_final` atual.

## Descartadas por ordem do dono
Notas 1, 4, 102 (legenda), 43 (cabelo). As ~17 notas herdadas do v5 (arquivo `feedback-dono-parte-1-v5-1812.md`, itens 1–17) ainda **não foram conferidas no v6 uma a uma**; nenhuma foi marcada "já resolvido no v6".

## Não feito
- Leitura das notas 9–104 uma a uma, mapeamento nota → mudança, `parte-1-v7.json`, render, `conferir`, PR. Nada foi renderizado: as medidas de áudio no v6 existem, mas o v7 não foi montado.
- Investigações soltas: ruído no início do trecho 14 (1047,22) sem causa fechada.

## Próximo passo
1. Consertar os 2 testes (`etiqueta__modo="caixa"`), rodar suíte completa.
2. Ler notas 9–104, marcar as do v5 como "já resolvido no v6" ou fazer.
3. Criar `partes/parte-1-v7.json` (copiar a v6, `saida` v7), montar com `systemd-run ... MemoryMax=2G`, `conferir`, olhar quadros de legenda/capítulo.
4. Lápis do mapa; PR (Atenção / Categoria / Sem issue; "Prova que falta:" para o que só o dono vê).
