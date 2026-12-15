# O vídeo tem um processo só, uma ferramenta só e um registro só

Entre 09/12 e 15/12 o dono gravou as partes 1 e 2 da série Software Factory e nada foi publicado. A retrospectiva de 15/12 mediu três causas, e cada decisão abaixo responde a uma delas. O processo que resulta está em [`docs/video/processo.md`](../video/processo.md).

## O que a retrospectiva mediu

- **O gargalo é a hora de gravação do dono.** A parte 1 custou 10 minutos gravando por minuto pronto; a parte 2, de 54 a 72, porque o treino e a gravação viraram o mesmo ato, ponto por ponto, atrás de uma frase modelo (14 minutos por ponto, contra a meta de 2). O inglês melhorou no caminho: de 129 para 150 palavras por minuto e de 9,8 para 5,1 recomeços por minuto.
- **Nada do que foi construído ficou.** 20 workers tocaram no vídeo e pelo menos 6 programas de montagem foram escritos, todos em pasta temporária, no PC ou em pasta solta. Cada edição saiu diferente da anterior, e os dados de treino só existiam em `/tmp`.
- **Ninguém assiste antes do dono.** Os modelos dos workers recebem texto e imagem. Erros de gravação apareceram dias depois ("callers" soando "colors" nas 3 tomadas que existem, as cenas 9 a 12 nunca gravadas), e duas rodadas de escolha de takes foram rejeitadas por atalho que só a auditoria do chief pegou.

## Decisões

1. **Ensaiar e gravar são sessões separadas, e a gravação é a cena inteira.** O ensaio guarda o que funcionou no treino (a página que ouve, a voz modelo, as medidas). A gravação usa três âncoras por cena e no máximo 3 tomadas. A análise da parte 1 já pedia isso: 109 trechos com 20 emendas no meio da frase são a origem do som robótico. Entra como teste A/B na primeira gravação, com minutos gravando por minuto pronto, recomeços e clareza como juízes.
2. **A ferramenta é `scripts/video/`, neste repo, com testes.** O vídeo não pertence a outro repo. Os agentes julgam e a ferramenta faz o resto; por isso as três regras do dono para takes (cobertura, tela, frase inteira) e as regras de estilo são checagens que reprovam, e a regra de 3 tomadas é contada por `cena`. Regra que só existia em página não se segurou: 71 anúncios de "Take" onde a regra dava 39.
3. **Os originais ficam no PC e o trabalho pesado roda lá.** A cópia do PC para a VPS andou entre 22 e 100 KB/s e empurrou as edições para cópias reduzidas, que o dono rejeitou pela qualidade. A VPS julga por uma cópia leve com os mesmos tempos. O Mac é reserva.
4. **O registro é único e mora num repositório privado só de dados, `video-dados`.** Fora de `/tmp`, que apaga sozinho; fora de `state/`, que o git ignora; e fora deste repo, onde pesaria no contexto de toda sessão e exporia a voz do dono. O que foi salvo em `/home/factory/video-dados/resgate-1512/` é convertido e vira o ponto zero do painel.
5. **A articulação é medida em toda gravação, pela mesma conta.** As análises de 09/12, 10/12 e 12/12 usaram contas diferentes e não se comparam por inteiro. `medir` passa a ser a única conta, e o ouvido do dono a calibra uma vez por parte.
6. **A publicação é pela API do YouTube, como não listado, e o dono torna público.** Desde 02/11/2026 um projeto sem auditoria pode enviar vídeo fora do modo privado; a API publica como público quando a privacidade falta, e por isso o campo é obrigatório no `publicar`.
7. **Modelo que assiste e ouve entra só depois de um teste.** A família Gemini 4 aceita vídeo com som pela API (de US$1,50 a US$4 por milhão de tokens no OpenRouter em 15/12, de 100 a 300 tokens por segundo de vídeo), mas ouve o som a 1 kbps. O teste é uma cena da parte 1, com teto de US$1, contra o Astra com as folhas, e o dono julga.
8. **A velocidade do vídeo final segue a fala.** Acelera só até 165 palavras por minuto, com teto de 1,09 vez. O corte 3 ficou em 177, acima da faixa de 150 a 165 que a análise da parte 1 dá para um falante não nativo ser entendido.

## O que fica de fora

A ferramenta em si: ela é construída pelos tickets, um comando por vez. As regras de estilo têm valores de partida e mudam com as amostras; a mudança é em `estilo.json` e em [`docs/video/estilo.md`](../video/estilo.md), sem ADR novo.
