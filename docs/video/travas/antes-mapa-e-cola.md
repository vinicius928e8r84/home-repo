# Travas antes da edição: o mapa de fala e a cola

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `mapa-de-fala-completo` (#236) | O ponto chega sem ideia, sem o que aparece ou sem ponte, ou com frase exata fora da abertura e dos fechos | Campos de cada ponto do `mapa_fala.json` | Todos presentes | Tirar a ponte de um ponto: reprova e diz o ponto |
| `ponto-com-tela-aponte-marque` (#236) | O dono grava sem saber o que mostrar, apontar e clicar | `tela`, `aponte`, `marque` e a imagem da tela em cada ponto | Todos presentes, imagem no disco | Tirar o `aponte` de um ponto: reprova e diz o ponto |
| `cenas-batem` (#236) | Uma cena falta no treino, na cola ou no mapa (a cena 12 do treino) | Cenas do roteiro, mapa de fala, prosódia, treino e cola | As mesmas em todos | Tirar a cena 12 do treino: reprova e diz "treino" |
| `cola-duas-linhas` (#236) | A frase da cola quebra em três linhas ou mais no monitor 2 | Cola aberta no Chromium a 1920×1080 | Até 2 linhas, letra de 40 px | Uma frase de 40 palavras: reprova |
| `mapa-em-ingles` (#236) | O mapa de gravação sai em português | Palavras de função do português nos títulos e quadros | Menos de 5% | Um quadro em português: reprova |
| `abrir-no-pc-completo` (#236) | Uma tela do bloco não está aberta na hora de gravar | Cada tela citada nos pontos do bloco contra `abrir-no-pc.json` | Toda tela com janela | Tirar a janela de uma tela: reprova |
