# Travas antes da edição: o treino

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `ligacoes-marcadas` (#235) | Frase com connected speech sem a ligação marcada; é a única marca de prosódia que o dono quer obrigatória | Consoante final seguida de vogal na mesma oração ("look at"), contra `ligacoes` da prosódia; e frase escrita na forma cheia onde ele contrai ("there is" por "there's"). A camada de fala nativa (`fala_nativa`) gera `ligacoes`, `reducoes` e `contracoes` pelo texto | Toda frase com ligação possível tem uma marca, e nenhuma forma cheia que ele contrai | Tirar as `ligacoes` de "look at this": reprova; escrever "There is" no lugar de "There's": reprova |
| `palavra-que-erro-tem-dica` (#235) | Palavra que ele erra ("callers", 0 de 14) sem dica de pronúncia | Palavras trocadas ou faltando no treino e na gravação, contra `en.say` | Erro em 2 tentativas ou menos de 60% de acerto exige `respell` | Tirar o `respell` de "callers": reprova |
| `alvos-de-pronuncia` (#235) | O treino não mira os cinco padrões que o dono pediu | Candidatos achados no texto (consoante final, -ed e -s, palavra forte) contra `alvos` | Todo candidato com alvo | Tirar os `alvos` de uma frase com -ed: reprova |
| `treino-com-fatias` (#235) | O dono não consegue ouvir uma frase, um trecho ou uma palavra | Áudio modelo e tempo de cada palavra no `dados.json`; resposta 206 a pedido de pedaço | Toda frase com fatias | Servidor que responde 200 inteiro a `Range`: reprova |
| `treino-ouve-frase-por-frase` (#235) | Ouvir frase por frase buga | E2E no Chromium com microfone falso | Cada frase toca só ela | Tocar a frase seguinte junto: reprova |
| `treino-frase-uma-linha` (#235) | A frase do treino quebra em duas linhas | Treino no Chromium a 1920×1080 | Uma linha na faixa larga (1500 px, fonte de 24 px, mínimo 22), partida em pedaços nas pausas | Pedaço que quebra, estoura a largura ou fonte menor que 22 px: reprova |
