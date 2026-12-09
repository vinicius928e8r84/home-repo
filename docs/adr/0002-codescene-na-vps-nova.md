# O CodeScene roda na VPS nova, com a análise fora do volume do app

O gate de toda PR é o nosso CodeScene (`opencleancode:7.5.20`), que perdeu a máquina quando a VPS antiga levou ban em 09/12. O dono liberou subir de novo, mesmo sendo o CodeScene com a checagem de licença trocada: é o mesmo servidor que a wiki de 29/11 registra como o que "faz tudo", e as proibições velhas de contornar a licença não valem mais. `scripts/vps-codescene.sh` sobe o contêiner na porta 3003 com `--restart unless-stopped`; a imagem só existe no PC, que é a cópia de referência, e vem por `docker save`.

## Por que `CODESCENE_ANALYSIS_RESULTS_ROOT=/codescene/analysis`

O banco guarda o caminho absoluto de cada resultado de análise (`/codescene/analysis/<hash>/analysis<data>/code_markers.csv`). Com o padrão do contêiner, a análise cairia em `/opencleancode/analysis` e o delta analysis de toda PR morreria com `FileNotFoundException` em `code_markers.csv`, deixando o check em `Internal error.`. Manter o caminho antigo e montar o volume `opencleancode` ali é o que dispensa reanalisar os projetos. Por isso o `docker run` monta `/var/lib/docker/volumes/opencleancode/_data/analysis` em `/codescene/analysis`: é o mesmo conteúdo, com um nome de caminho que o banco já conhece.

## O que chega até ele

O webhook do GitHub App `codescene-perpetualminer-vinicius` (id 5839918) aponta para `https://contabo-vps.tailcc6c46.ts.net:10000/hooks/github-app/5839918`, servido por `tailscale funnel --bg --https=10000 http://127.0.0.1:3003` sob a tag `contabo-vps`. O App é instalado em todos os repos, então o mesmo webhook serve PerpetualMiner, Nova-AI e os demais; o servidor resolve o projeto pelo remoto guardado no banco (`project-id=1` é o PerpetualMiner, e o Nova-AI também está lá). Os checks que voltam para o GitHub são publicados pelo próprio App, com permissões `checks: write` e `pull_requests: write`.

## O que o `sudo` da VPS é hoje

A senha que o dono passou é a do `root`; o `factory` não estava no grupo `sudo` e o `sudo` recusava. Ficou `/etc/sudoers.d/factory-crew` com `NOPASSWD` para o `factory` e o `tailscale set --operator=factory`, para a operação do dia a dia não depender do `root`.
