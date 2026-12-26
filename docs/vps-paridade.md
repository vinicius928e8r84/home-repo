# VPS antiga contra VPS nova

A VPS antiga caiu e não dá para entrar nela. Este levantamento vem do que ficou escrito: `scripts/vps-setup.sh`, `AGENTS.md`, os docs de `docs/research/`, o histórico do git e as conversas do PC que citam a VPS. Não existe `state/crew/_chief/handoff.md` em lugar nenhum, então o que a antiga tinha **fora do que está escrito** não dá para saber. Quando uma linha diz "sem rastro", é isso.

Fora de escopo por decisão do dono: o firstmate e o Time dele (desligados) e o CodeScene self-hosted (veja a nota no fim).

A VPS nova refaz-se do zero com:

```bash
tr -d '\r' < scripts/vps-setup.sh | ssh vps GH_OWNER="$(gh api user --jq .login)" bash -s
```

O script é idempotente. Rodado na VPS nova, a segunda rodada só confirma o que já existe. A parte de pacotes, Node, uv, gh, Tailscale e Claude Code também foi rodada duas vezes num Ubuntu 24.04 limpo (container), que é o caminho do zero. A única coisa que ainda baixa e executa um instalador é o `setup_24.x` do NodeSource; uv, gh, Tailscale e Claude Code vêm de repositório apt assinado, de tarball com hash ou de versão fixa no npm.

## Ferramentas

| Item | Antiga | Nova | Como a nova ficou |
|---|---|---|---|
| Node | versão não registrada | v24.24.0 | `vps-setup.sh` troca a fonte do nodesource para 24, a versão de todos os workflows de CI |
| Python, pip | python3 | python 3.12 e pip | pacotes do apt |
| uv | sim | 0.13.13 | quando falta, instala o tarball da versão fixa, com sha256 conferido (sem `curl \| sh`); um uv que já existe fica como está. O Python 3.13 vem do `anki-de-teste.py preparar`; o 3.9 já estava instalado pelo uv e não achei quem o peça |
| cron | sim (o ceifador roda nele) | sim | pacote `cron`; sem ele o script do zero parava no `crontab` |
| git, gh, curl, jq, rg, fd, tmux, ffmpeg, unzip, rsync, htop, lsof, make, gcc | sim | sim | `APT_PACKAGES` no script; `zip` e `xvfb` faltavam e foram instalados |
| Claude Code | sim | 2.1.340, build nativo que se atualiza sozinho | quando falta, `npm install -g` da versão fixa 2.1.340 (o npm confere a integridade). Um Claude Code que já existe, como o nativo desta VPS, fica como está e o script só imprime a versão |
| Pi 1.10.0 e pi-claude-bridge | sim | sim | já no script |
| Herdr 0.9.5 e a ponte do PC | sim | sim | já no script |
| `quota-axi` | 0.1.60 | 0.1.69 | npm global em `~/.local`; `scripts/crew_cota.py` precisa dele |
| `ruff` 0.17.6 | sem rastro | instalado | `uv tool install` da versão fixa, com link em `/usr/local/bin`: o freios roda `ruff` do PATH, e um `ssh` sem login ou um serviço não têm `~/.local/bin` nele |
| ESLint do freios | por checkout | por clone | `npm ci --prefix scripts/freios` em cada clone; as worktrees dele usam uma instalação só (`python scripts/freios/dependencias.py --todas` liga as já abertas) |
| `lavish-axi` | 0.1.98 pelo `npx` | pelo `npx -y` | roda sob demanda, não precisa instalar |
| `gh-axi`, `tasks-axi`, `chrome-devtools-axi`, `agent-browser` | citados nos docs e no histórico | não instalados | não achei quem dependa deles na VPS; entram em Sugestões |
| Tailscale | sim (as pontes SSH com o PC e o Mac passam por ele) | sim, com login feito | repositório apt oficial, com a chave assinada; o login é do dono |
| Docker | só para o CodeScene | sim | só serve ao CodeScene, fora do `vps-setup.sh` |
| `cloudflared`, `wrangler` | sem rastro | não instalados | sem token do Cloudflare não há o que fazer com eles |

## Navegador e provas

| Item | Antiga | Nova | Como a nova ficou |
|---|---|---|---|
| Chromium do Playwright 1.63.0 | sim (citado em `Nova-AI/docs`) | `chromium-1243` (153) e `chromium_headless_shell` | `npm run setup` em `PerpetualMiner/e2e` |
| Bibliotecas de sistema do Chromium | necessárias para o Chromium abrir | sim | `playwright install-deps chromium`, só quando o Chromium não abre (evita atualizar pacote à toa) |
| Xvfb | sem rastro na antiga; os workflows de CI do PerpetualMiner usam para provas com janela | `Xvfb` e `xvfb-run` | pacote `xvfb` |
| Fontes do e2e | pedidas pelo workflow de testes do PerpetualMiner | `fonts-dejavu-core` | pacote |
| Anki de teste (Qt `offscreen`, aqt 26.9.4) | sim | `~/.cache/pm-anki-de-teste` | `anki-de-teste.py preparar` do PerpetualMiner |

## Serviços, cron e configuração

| Item | Antiga | Nova | Como a nova ficou |
|---|---|---|---|
| `crew-herdr.service` (systemd de usuário) com linger | sim | ativo | já no script |
| Cron do ceifador de sessões sshd, a cada 5 min | sim | uma linha no crontab | já no script; veja [Sessões ssh penduradas](#sessões-ssh-penduradas) |
| `~/.config/herdr/config.toml` com `resume_agents_on_restore = false` | sim | sim | já no script |
| Override de compactação do Pi para cada modelo | sim | sim | já no script |
| Clones de `home-repo`, `Nova-AI`, `PerpetualMiner` | sim | sim | já no script |
| Firewall | sem rastro | ufw ativo: OpenSSH e a interface do Tailscale | já estava |
| Backup | sem rastro | nenhum | nada no repo fala de backup da VPS; entra em Sugestões |
| Vigia | sim | do trabalho do vigia | não é do `vps-setup.sh` |
| Firstmate e Time | sim | desligados | fora de escopo |

## Acesso a outras máquinas

| Item | Antiga | Nova | Como a nova ficou |
|---|---|---|---|
| Apelidos SSH `windows-pc`, `fm-mac`, `iphone8` e `vps` em `~/.ssh/config` | o `crew_recursos.py` lê o Mac pelo `fm-mac` | os quatro existem | o script confere se cada `Host` está lá; não escreve o arquivo, porque ele leva endereços e usuários do dono |
| Chaves privadas `id_ed25519` e `id_ed25519_iphone8` | sim | presentes | o script confere existência e modo 600 |
| `id_ed25519_teste_socio` | sem rastro | presente | não é do `vps-setup.sh` |
| `authorized_keys` | sim | presente | o dono acrescenta as máquinas que devem entrar |

## Credenciais (caminho e modo, nunca o valor)

| Caminho em `~` | Quem lê | Estado |
|---|---|---|
| `.claude/.credentials.json` | Claude Code, bridge, `quota-axi` | presente, 600 |
| `.config/gh/hosts.yml` | `gh` e o git | presente, 600 |
| `.config/perpetualminer/firebase-adminsdk.json` | conta de serviço do Firebase do PerpetualMiner | **copiada** do Mac do dono, 600. Nenhum código do repo lê esse caminho hoje; o caminho é escolha desta tarefa |
| `.config/perpetualminer/openai-test.env` | chave da OpenAI para os testes do PerpetualMiner | falta. Caminho proposto |
| `.config/firstmate-secrets/cloudflare.env` | skill `buy-domain` (`CF_API_TOKEN`); o nome da pasta é legado | falta |
| `.config/aapanel/servers/prod.json` e `credentials/prod.password` | skills `aapanel` e `buy-domain` | faltam |
| `.config/freios/nomes.txt` | freios `dados_pessoais` (lista de nomes, um por linha) | falta |
| Chave privada do GitHub App do CodeScene | CodeScene | falta; veja a nota abaixo |

O `vps-setup.sh` cria as pastas, põe modo 600 no que existir e imprime `ok` ou `MISSING` por caminho, sem abrir nenhum arquivo.

## Sessões ssh penduradas

O NAT entre o PC e a VPS perde o fim das conexões: no PC a conexão já fechou, e na VPS a sessão `sshd: factory@notty` segue aberta, sem processo filho. Sem `ClientAliveInterval` no sshd da VPS, cada uma só cai pelo keepalive do TCP, depois de umas 2 h. O Vigia do PC abre umas 6 conexões por minuto à VPS, e em 27/11 havia cerca de 780 delas, com mais de 1,5 GB de memória (issue #108).

Até o dono pôr `ClientAliveInterval` no sshd, quem segura o número é o ceifador (`scripts/ceifador-ssh.sh`). O cron do `factory` o roda a cada 5 min. Ele mata a sessão `sshd: factory@notty` que não tem filho e não teve atividade (troca de contexto) há 30 min. Sessão com filho, de outro usuário ou com terminal não é tocada. O log fica em `~/.cache/ceifador-ssh/log`. Para ver quantas sessões há agora: `pgrep -fc "sshd: factory@notty"`.

O teto fica perto de 35 min de conexões do PC (30 min parada mais até 5 min até o cron passar). Por isso o Vigia do PC abre uma conexão por minuto à VPS: ele empurra o estado no máximo uma vez a cada 60 s e lê os recursos só do próprio PC (a VPS lê os dela e os do Mac). Dá cerca de 35 sessões; `scripts/test_crew_vigia_ssh.py` conta as conexões de 2 h de Vigia e reprova a partir de 50. O que zera o problema é o `ClientAliveInterval` no sshd (item do dono).

## O que só o dono pode dar

1. **Chave da OpenAI de teste** (de preferência de um projeto com limite de gasto, como pede o ADR 0012 do PerpetualMiner). No PC só existe `openai-wallpaper.env`, de outra finalidade; não copiei por palpite.
2. **Token do Cloudflare** (`CF_API_TOKEN`) para `~/.config/firstmate-secrets/cloudflare.env`.
3. **Arquivos do aaPanel**: `prod.json` e `prod.password`.
4. **Lista de nomes do freios** (`nomes.txt`). Sem ela o freios só confere e-mail, IP e caminho de usuário.
5. **Chave privada do GitHub App** do CodeScene, se o dono quiser mesmo o CodeScene.

## Nota sobre o CodeScene

O brief desta tarefa proíbe instalar ou copiar o CodeScene. O ADR 0002 (`docs/adr/0002-codescene-na-vps-nova.md`, PR #138, já na main) registra que o dono liberou subir o `opencleancode` de novo na VPS nova, e o container já roda lá, subido por outro trabalho. Este trabalho não o instalou, não o tocou e não o põe no `vps-setup.sh`; `scripts/vps-codescene.sh` segue como está. Quem decide qual dos dois vale é o dono.
