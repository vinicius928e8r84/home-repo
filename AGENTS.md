# Home Repo

Ponto de partida do agente: os skills que valem em qualquer repo e os ponteiros para os outros repos.

Na primeira mensagem de cada sessão, rode `python scripts/crew.py mesa` e resuma ao usuário onde paramos: decisões pendentes, o que roda e o que travou.

## Skills

Os skills daqui valem para qualquer repo; o que serve a um repo só vive nele. Skill novo entra aqui quando o usuário pedir.

Um skill daqui age no repo do trabalho: glossário, ADRs, specs, tickets e pesquisas vão para o repo de que a tarefa trata, seguindo o `docs/agents/` dele quando existir. Ficam neste repo (`GLOSSARY.md` no lugar de `CONTEXT.md`) só quando a tarefa é sobre ele ou cruza repos.

## Freios

`python scripts/freios/freios.py --commit` confere tamanho e comentários do que está no commit; `--tudo` confere o índice inteiro e os commits da branch. Cada verificação diz o conserto quando falha. O teto de tamanho e de comentários de cada arquivo é a medida dele na `main` (calculada na hora, no ponto em que a branch saiu dela): encolher passa sem editar nada, crescer reprova e arquivo novo nasce dentro dos limites. Os tetos ficam em `limites.json` e as exceções, com motivo, num só arquivo, `excecoes.json` (que o ruff e o ESLint também leem); mudar um deles é decisão do dono. Num clone novo, rode `npm ci --prefix scripts/freios` uma vez: ele instala o ESLint e liga os ganchos (`.githooks`); sem isso, os freios e a mesa avisam.

O pre-push roda `freios.py --push` em até 5 s: só os arquivos mudados e os testes marcados em `scripts/freios/rapidos.json`; a suíte inteira fica no CI.

## Wiki

`wiki/index.md` é o ponto de entrada. Consulte antes de perguntar algo ao usuário; o que ele ensinar de duradouro sobre si vai para a pasta pessoal (`scripts/pessoal.py`), fora deste repo; depois de gravar lá, rode `python scripts/pessoal.py sincronizar`.

## Post do X

Antes de escrever ou refazer um post, leia `docs/post-do-x.md`: sem uma frase do dono sobre o assunto, o primeiro passo é perguntar a ele.

## Outros repos

Antes de trabalhar em um deles, rode `git pull` (o clone local fica atrás do GitHub) e leia o AGENTS.md dele. Os skills de um repo não carregam aqui: quando a tarefa pedir um, leia o `SKILL.md` dele em `.claude/skills/<nome>/` como arquivo e siga-o.

Para delegar a agentes, cada um no seu worktree: `python scripts/crew.py --help`. Os caminhos e remotes dos repos estão em `repos.json`. O chief e o vigia rodam na VPS (`CREW_CHIEF_AQUI=1`): sem `--host`, a Tarefa fica lá e, sem Folga, entra na Fila (`python scripts/crew.py fila`). PC e Mac são máquinas de trabalho: o vigia de cada uma empurra o estado para a VPS (`CREW_CHIEF_EM=vps`) e o board mostra os workers delas. `--host pc` ou `--host mac` só para prova que precisa da máquina; os comandos desses workers vão por ssh ao `crew.py` dela. A VPS se refaz do zero com `tr -d '\r' < scripts/vps-setup.sh | ssh vps bash -s`.
