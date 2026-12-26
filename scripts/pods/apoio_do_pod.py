import datetime
import json
import os
import subprocess
from unittest import mock

import base
import entrega
import trabalho
from apoio_de_teste import COLETAR, TAREFA, Caso

SSH = """#!/usr/bin/env bash
[ -e "$MENTIRA/ssh-caiu" ] && { echo 'Connection timed out' >&2; exit 255; }
for comando in "$@"; do :; done
[ -e "$MENTIRA/relatorio-mudo" ] && [[ "$comando" == *report.md* ]] && exit 255
export HOME="$MENTIRA/pod"
cd "$HOME" && exec bash -c "$comando"
"""
GH = """#!/usr/bin/env bash
[ "$2" = list ] && echo '[]' || echo "$@" >> "$MENTIRA/gh.log"
"""
AUTOR = {"GIT_%s_%s" % (quem, campo): "teste" for quem in ("AUTHOR", "COMMITTER") for campo in ("NAME", "EMAIL")}


class CasoComPod(Caso):
    def setUp(self):
        super().setUp()
        self.raiz = self.pasta.name + "/mentira"
        self.crew_state = self.raiz + "/estado-do-crew"
        for pasta in ("bin", "pod/worktrees", "pod/crew-state/home-t1", "estado-do-crew/home-t1"):
            os.makedirs(os.path.join(self.raiz, pasta))
        for nome, texto in (("ssh", SSH), ("gh", GH)):
            self.escrever("bin/" + nome, texto)
            os.chmod(self.onde("bin/" + nome), 0o755)
        self.escrever("ssh.config", "")
        self.comandos, self.avisos, self.fila = [], [], set()
        ambiente = dict(AUTOR, MENTIRA=self.raiz, CREW_STATE_DIR=self.crew_state, PATH=self.onde("bin") + ":" + os.environ["PATH"], GIT_CONFIG_GLOBAL="/dev/null")
        for troca in (mock.patch.dict(os.environ, ambiente), mock.patch.object(base, "CREW", os.path.join(os.path.dirname(base.AQUI), "crew.py")),
                      mock.patch.object(base, "REPOS", ("home-repo",)), mock.patch.object(base, "avisar", self.avisos.append),
                      mock.patch.object(trabalho, "crew", self.crew), mock.patch.object(entrega, "coletar", COLETAR), mock.patch.object(entrega, "ESPERA_ENVIO", 0),
                      mock.patch.object(entrega, "clone_na_vps", lambda _: self.onde("vps"))):
            troca.start()
            self.addCleanup(troca.stop)
        self.montar_os_repos()
        self.agente("home-t1")
        with base.mudar() as estado:
            estado.update(pods={"pod-1": dict(id="p1", criado=0, preco=0.48, instalado=1, vagas=12)}, fim=9e9, util=9e9, agentes=8, cota_liberada=False,
                          tarefas=[dict(TAREFA, repo="home-repo", tarefa="t1", estado="aberta", pod="pod-1", worker="home-t1", desde=1000.0)])

    def crew(self, *args, **_):
        self.comandos.append(args)
        return dict(ok=True, fila=[dict(name=nome) for nome in sorted(self.fila)])

    def onde(self, caminho):
        return os.path.join(self.raiz, caminho)

    def escrever(self, caminho, texto):
        with open(self.onde(caminho), "w", encoding="utf-8") as f:
            f.write(texto)

    def git(self, pasta, *args):
        return subprocess.run(["git", "-C", self.onde(pasta), *args], check=True, capture_output=True, text=True).stdout.strip()

    def montar_os_repos(self):
        self.git(".", "init", "-q", "--bare", "-b", "main", "origem")
        self.git(".", "clone", "-q", self.onde("origem"), "vps")
        self.git("vps", "commit", "-q", "--allow-empty", "-m", "começo")
        self.git("vps", "push", "-q", "origin", "HEAD:main")
        self.git(".", "clone", "-q", self.onde("origem"), "pod/home-repo")
        self.git("pod/home-repo", "worktree", "add", "-q", "-b", "pi/t1", self.onde("pod/worktrees/home-repo-t1"), "origin/main")
        self.escrever("pod/worktrees/home-repo-t1/feito.txt", "trabalho sem commit")
        self.escrever("pod/crew-state/home-t1/report.md", "o relatório")

    def agente(self, nome, tarefa="t1", **campos):
        os.makedirs(os.path.join(self.crew_state, nome), exist_ok=True)
        meta = dict(name=nome, task=tarefa, repo="home-repo", branch="pi/" + tarefa, host="pod-1", pane="p", started=datetime.datetime.now().astimezone().isoformat())
        self.escrever("estado-do-crew/%s/meta.json" % nome, json.dumps(dict(meta, **campos)))

    def ligar_defeito(self, nome):
        self.escrever(nome, "")

    def tirar_defeito(self, nome):
        os.remove(self.onde(nome))

    def fechados(self):
        return [args[1] for args in self.comandos if args[0] == "close"]

    def na_origem(self, branch):
        return self.git("origem", "branch", "--list", branch).strip(" *+")

    def tarefa(self):
        return base.ler()["tarefas"][0]

    def mudar_tarefa(self, **campos):
        with base.mudar() as estado:
            estado["tarefas"][0].update(campos)
