# Home Repo

Ponto de partida do agente: os skills que valem em qualquer repo e os ponteiros para os outros repos.

Na primeira mensagem de cada sessão, rode `python scripts/crew.py mesa` e resuma ao usuário onde paramos: decisões pendentes, o que roda e o que travou.

## Skills

Os skills daqui valem para qualquer repo; o que serve a um repo só vive nele. Skill novo entra aqui quando o usuário pedir.

Um skill daqui age no repo do trabalho: glossário, ADRs, specs, tickets e pesquisas vão para o repo de que a tarefa trata, seguindo o `docs/agents/` dele quando existir. Ficam neste repo (`GLOSSARY.md` no lugar de `CONTEXT.md`) só quando a tarefa é sobre ele ou cruza repos.

## Freios

`python scripts/freios/freios.py --commit` confere tamanho e comentários do que está no commit; `--tudo` confere o índice inteiro e os commits da branch. Cada verificação diz o conserto quando falha. O teto de tamanho e de comentários de cada arquivo é a medida dele na `main` (calculada na hora, no ponto em que a branch saiu dela): encolher passa sem editar nada, crescer reprova e arquivo novo nasce dentro dos limites. Os tetos ficam em `limites.json` e as exceções, com motivo, num só arquivo, `excecoes.json` (que o ruff e o ESLint também leem); mudar um deles é decisão do dono. O ESLint pede `npm ci --prefix scripts/freios` uma vez; sem isso o freio avisa e pula. Ligue os ganchos uma vez por clone com `git config core.hooksPath .githooks`.

O pre-push roda `python scripts/freios/freios.py --push` em até 5 segundos: tamanho, comentários e lint só dos arquivos que mudaram contra a `main` mais os testes rápidos marcados em `scripts/freios/rapidos.json` (`no_pre_push: true`, cada módulo bem abaixo de 1 s, soma dentro do orçamento do arquivo). A suíte inteira roda só no CI (`--tudo` e `python -m unittest discover`). Para pôr um teste no pre-push, meça-o e registre em `rapidos.json`; passou do orçamento, o freio `rapidos` e `test_rapidos` reprovam e dizem qual módulo tirar.

## Wiki

`wiki/index.md` lista o que se sabe sobre o usuário e o trabalho dele fora do código. Consulte-o antes de perguntar algo ao usuário e grave lá o que ele ensinar de duradouro.

## Outros repos

Antes de trabalhar em um deles, rode `git pull` (o clone local fica atrás do GitHub) e leia o AGENTS.md dele. Os skills de um repo não carregam aqui: quando a tarefa pedir um, leia o `SKILL.md` dele em `.claude/skills/<nome>/` como arquivo e siga-o.

Para delegar a agentes, cada um no seu worktree: `python scripts/crew.py --help`. Os caminhos e remotes dos repos estão em `repos.json`. O chief e o vigia rodam na VPS (`CREW_CHIEF_AQUI=1`): sem `--host`, a Tarefa fica lá e, sem Folga, entra na Fila (`python scripts/crew.py fila`). PC e Mac são máquinas de trabalho: o vigia de cada uma empurra o estado para a VPS (`CREW_CHIEF_EM=vps`) e o board mostra os workers delas. `--host pc` ou `--host mac` só para prova que precisa da máquina; os comandos desses workers vão por ssh ao `crew.py` dela. A VPS se refaz do zero com `tr -d '\r' < scripts/vps-setup.sh | ssh vps bash -s`.

- Nova-AI (port do Nova AI para macOS + iPhone, em Electron).
- PerpetualMiner (extensão Chrome que minera frases e as envia ao Anki).
- Firstmate: desativado (morreu com a VPS velha); o vigia não o consulta mais.
