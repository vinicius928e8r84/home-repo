# Travas antes da edição: o treino

| Trava | O erro que ela impede | O que mede | Limiar | Teste de mutante |
|---|---|---|---|---|
| `ligacoes-marcadas` (#235, experimental) | Frase com connected speech sem a ligação marcada; é a única marca de prosódia que o dono quer obrigatória; experimental até o gerador de prosódia (#235) marcar ligações, porque nenhum prosodia.json de hoje tem `ligacoes` | Consoante final seguida de vogal na mesma oração ("look at"), contra `ligacoes` da prosódia | Toda frase com ligação possível tem uma marca | Tirar as `ligacoes` de "look at this": reprova ("experimental: reprovaria") |
| `palavra-que-erro-tem-dica` (#235) | Palavra que ele erra ("callers", 0 de 14) sem dica de pronúncia | Palavras trocadas ou faltando no treino e na gravação, contra `en.say` | Erro em 2 tentativas ou menos de 60% de acerto exige `respell` | Tirar o `respell` de "callers": reprova |
| `alvos-de-pronuncia` (#235) | O treino não mira os cinco padrões que o dono pediu | Candidatos achados no texto (consoante final, -ed e -s, palavra forte) contra `alvos` | Todo candidato com alvo | Tirar os `alvos` de uma frase com -ed: reprova |
| `treino-com-fatias` (#235) | O dono não consegue ouvir uma frase, um trecho ou uma palavra | Áudio modelo e tempo de cada palavra no `dados.json`; resposta 206 a pedido de pedaço | Toda frase com fatias | Servidor que responde 200 inteiro a `Range`: reprova |
| `treino-ouve-frase-por-frase` (#235) | Ouvir frase por frase buga | E2E no Chromium com microfone falso | Cada frase toca só ela | Tocar a frase seguinte junto: reprova |
| `treino-frase-uma-linha` (#235) | A frase do treino quebra em duas linhas | Treino no Chromium a 1920×1080 | Uma linha | Uma frase longa demais: reprova |
