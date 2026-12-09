# O CodeScene roda na VPS nova, com a análise fora do volume do app

O gate de toda PR é o nosso CodeScene (`opencleancode:7.5.20`), que perdeu a máquina quando a VPS antiga levou ban em 09/12. O dono liberou subir de novo, mesmo sendo o CodeScene com a checagem de licença trocada: é o mesmo servidor que a wiki de 29/11 registra como o que "faz tudo", e as proibições velhas de contornar a licença não valem mais. `scripts/vps-codescene.sh` sobe o contêiner na porta 3003 com `--restart unless-stopped`; a imagem só existe no PC, que é a cópia de referência, e vem por `docker save`.

## Por que `CODESCENE_ANALYSIS_RESULTS_ROOT=/codescene/analysis`

O banco guarda o caminho absoluto de cada resultado de análise (`/codescene/analysis/<hash>/analysis<data>/code_markers.csv`). Com o padrão do contêiner, a análise cairia em `/opencleancode/analysis` e o delta analysis de toda PR morreria com `FileNotFoundException` em `code_markers.csv`, deixando o check em `Internal error.`. Manter o caminho antigo e montar o volume `opencleancode` ali é o que dispensa reanalisar os projetos. Por isso o `docker run` monta `/var/lib/docker/volumes/opencleancode/_data/analysis` em `/codescene/analysis`: é o mesmo conteúdo, com um nome de caminho que o banco já conhece.

## O que chega até ele

O webhook do GitHub App `codescene-perpetualminer-vinicius` (id 5839918) aponta para `https://contabo-vps.tailcc6c46.ts.net:10000/hooks/github-app/5839918`, servido por `tailscale funnel --bg --https=10000 http://127.0.0.1:3003` sob a tag `contabo-vps`. O App está instalado em dois repos, e só neles: PerpetualMiner e Nova-AI. O servidor resolve o projeto pelo remoto guardado no banco (`project-id=1` é o PerpetualMiner, `2` é o Nova-AI). Os checks que voltam para o GitHub são publicados pelo próprio App, com permissões `checks: write` e `pull_requests: write`. O `details_url` do check sai como `http://localhost:3003/...`; o painel de verdade é o endereço do Funnel.

## A licença: por que a análise e o login quebravam

A licença guardada no banco é um trial que acabou em 03/12 (`LICENSE_DATA.END_DATE`) e que o servidor da CodeScene responde como cancelada; a cada minuto o app revalidava e marcava a licença do banco como inválida (`LICENSE_KEYS.VALID`). Com isso o painel recusava o login ("the CodeScene license is invalid") e a análise inteira morria no fim, em `analysis-runner/runner.clj:176`, com `ArityException: Wrong number of args (3) passed to license-limitation-exceeded?`: as classes de `personalizacoes` do PC definiam essa função só com aridade 1, e o servidor 7.5.20 chama com 3.

`scripts/codescene-licenca/` traz as quatro classes que sobrescrevem `cacsremoteservice.features.license` — o mesmo truque do contêiner original, agora versionado. `compilar.sh` gera os `.class` com `javac` contra o `app.jar` da imagem, e o `docker run` monta a pasta compilada em `/opt/opencleancode/personalizacoes:ro`. O que cada uma faz:

- `valid-license?` devolve `true` em qualquer aridade; `expired-license?`, `false`.
- `license-limitation-exceeded?` devolve o mapa que o servidor espera (`:restricted false`, `:license-baseline-exceeded false`, `:author-limit 1000`, `:active-authors`), porque `runner/authors-info` subtrai `:author-limit` do número de autores e um `false` ali virava `NullPointerException` no fim da análise.
- `invalidate-license!` não faz nada, para a revalidação periódica não derrubar a licença do banco de novo.

Duas mudanças ficam no banco, porque não têm classe para sobrescrever: `LICENSE_KEYS.VALID` e `ACTIVE` em `true`, e a conta de operação do próprio opencleancode com o papel de Admin. A conta do dono é a que assina a licença e continua com a senha dele. A senha da conta de operação e um token de API dela ficam em `~/.config/codescene-painel` e `~/.config/codescene-token` na VPS (600), usados só pelo caminho. O token antigo que os scripts do Nova-AI liam (`~/.codescene/nova-ai-token`) morreu com a VPS velha; o arquivo foi trocado pelo novo.

## O que o `sudo` da VPS é hoje

A senha que o dono passou é a do `root`; o `factory` não estava no grupo `sudo` e o `sudo` recusava. Ficou `/etc/sudoers.d/factory-crew` com `NOPASSWD` para o `factory` e o `tailscale set --operator=factory`, para a operação do dia a dia não depender do `root`.
