import json
import re

import base

NOME_DE_TAREFA = re.compile(r"[a-z0-9][a-z0-9-]{1,24}")
AVISO_DO_POD = """
Você roda num pod alugado, que é apagado com hora marcada. Regras daqui, acima do resto do brief:
- Só código público. Não procure nem peça chave, token ou dado do dono.
- Não há login do GitHub: nada de push, PR nem `gh`. Faça commits locais e pequenos na sua branch; a VPS os busca sozinha e abre a PR quando você escrever o relatório e parar.
- Commit a cada passo que funciona: o que não estiver em commit pode se perder.
- Nada de chamada paga a API de IA. Use os serviços de mentira dos testes.
- A máquina tem 16 núcleos e 32 GB, divididos com até 19 outros agentes. `free` e `uptime` mostram o servidor inteiro, não o pod: leia `/sys/fs/cgroup/memory.stat` (linha `anon`) e `/sys/fs/cgroup/cpu.pressure`. Suíte inteira, e2e e mutação só com `python3 ~/home-repo/scripts/crew.py pesado -- <comando>`: juntas elas dividem 8 núcleos. Fora disso, rode só o teste do arquivo em que mexe, com no máximo 2 processos.
- Outros agentes dividem este /tmp. Todo script, cópia e saída seus ficam em `$TMPDIR`, que é só seu; nunca `/tmp/mut.py` e parecidos. Processo só se para pelo PID que você abriu: nada de pkill, killall ou apagar o que você não criou.
- Esperando um comando de segundo plano, acompanhe a saída dele em vez de dormir às cegas.
- Escreva o relatório ao terminar, mesmo que não tenha achado nada: é ele que avisa a VPS.
"""
PARTIR_DE = """
Antes de tudo, ponha a sua branch em cima da branch `{0}`: `git fetch origin {0} && git reset --hard FETCH_HEAD`. Não mexa nela. A sua PR será empilhada nela.
"""


def ler_tarefas(arquivo):
    with open(arquivo, encoding="utf-8") as f:
        tarefas = json.load(f)
    for t in tarefas:
        if t["repo"] not in base.REPOS or not NOME_DE_TAREFA.fullmatch(t["tarefa"]):
            raise SystemExit("recusado: repo ou nome fora da regra em %r" % t.get("tarefa"))
        if not t.get("avanca", "pi/").startswith("pi/"):
            raise SystemExit("recusado: %s só pode avançar uma branch pi/" % t["tarefa"])
        faltam = [campo for campo in ("tipo", "triagem", "pedido", "pronto") if not t.get(campo)]
        if faltam:
            raise SystemExit("recusado: %s sem %s" % (t["tarefa"], ", ".join(faltam)))
    if len({t["tarefa"] for t in tarefas}) != len(tarefas):
        raise SystemExit("recusado: nome de tarefa repetido")
    return [dict(t, estado="espera") for t in tarefas]
