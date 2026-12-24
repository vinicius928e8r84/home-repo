import argparse
import contextlib
import datetime
import importlib.util
import io
import json
import os
import re
import signal
import subprocess
import sys
import time
import types

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))

from scripts import secondmate_regras as regras  # noqa: E402

USO = """secondmates: um agente de longa duração por projeto (CloakBrowser, Nova-AI, PerpetualMiner) que cuida das PRs dele.

  python scripts/secondmates.py ligar [repo ...]       abre os secondmates que faltam (Pi, rota `secondmate`) e o vigia
  python scripts/secondmates.py desligar [repo ...]    fecha os secondmates (a branch fica) e para o vigia
  python scripts/secondmates.py estado                 quem está no ar
  python scripts/secondmates.py vigiar [--uma-vez]     o vigia: acorda o secondmate certo a cada relatório novo
  python scripts/secondmates.py prs <repo>             cada PR aberta com o passo em que está e o que fazer
  python scripts/secondmates.py pode-mesclar <repo> <N>
  python scripts/secondmates.py mesclar <repo> <N>     confere as regras no head atual e só então mescla

Todo comando imprime JSON; uma falha imprime {"ok": false, ...} e sai com 1."""
PRONTO = "Nunca termina: o secondmate fica no ar até `secondmates.py desligar`."
PEDIDO = "cuide das PRs de {repo}: leia os relatórios dos workers, abra revisões, monte lotes de prova e mescle o que as regras deixam."
ESPERA_DO_BATIMENTO = 90
VOLTAS_DO_RERUN = 3
ESPERA_DO_RERUN = 15
LIMITE_DO_RERUN = 900
PROVAS = {
    "Nova-AI": (
        "O merge espera só a prova do Mac: `python \"{home}/scripts/crew.py\" spawn Nova-AI prova-mac-<dia> --type research --model opus --request "
        "\"Nova-AI: rode node scripts/prova/lote.js mac --publicar --pr <A> --pr <B> (leia scripts/prova/README.md); o lote pega lockf /tmp/fm-mac.lock "
        "sozinho. Confira antes que os heads não mudaram. Solte a trava assim que o lote acabar, publique a prova no head exato e diga o estado do "
        "Registro de cada PR.\" --done \"Prova do lote do Mac publicada em cada PR no head exato e o estado do Registro no relatório.\"`. "
        "A prova do Windows é registrada e não bloqueia o merge: quando valer, outro worker com `--host local` roda "
        "`node scripts/prova/lote.js windows --publicar --pr ...` segurando `ssh vps flock /tmp/iphone8-pc.lock`."
    ),
    "cloakbrowser-perfis": (
        "Corrida única no Mac: `python \"{home}/scripts/crew.py\" spawn cloakbrowser-perfis prova-<dia> --type research --model opus --request "
        "\"cloakbrowser-perfis: corrida única no Mac de prova dos roteiros scripts/prova/roteiros/<PR>.md das PRs #<A>, #<B> (revisão CLEAN no head; "
        "confira os heads com gh pr view). Pegue lockf -t 3600 /tmp/fm-mac.lock uma vez para a corrida e solte assim que ela acabar. Rode com "
        "LIC_OFF=1 e o navegador oficial baixado na hora, pastas de dados temporárias, nunca os perfis reais do dono. Publique a Prova real no head "
        "exato de cada PR dizendo LIC_OFF=1 e que o navegador foi baixado na hora.\" --done \"Prova real publicada em cada PR no head exato, trava "
        "solta e o estado do Registro no relatório.\"`. Prova da CloakBrowser sem LIC_OFF=1 não vale."
    ),
    "PerpetualMiner": "O PerpetualMiner não tem lote de prova (scripts/prova/lote.js): avise o chief com as PRs que esperam prova, e ele decide como provar.",
}


def carregar_crew():
    spec = importlib.util.spec_from_file_location("crew", os.path.join(AQUI, "crew.py"))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


crew = carregar_crew()


def vigia():
    return crew.module("secondmate_vigia")


def pasta():
    return vigia().pasta()


def batimento():
    return os.path.join(pasta(), "vigia.json")


def do_repo(repo):
    dados = crew.load("repos.json").get(repo)
    if not dados:
        raise crew.Fail("repo", "no repo %r in repos.json" % repo)
    return dados


def repositorio(repo):
    achado = regras.slug(do_repo(repo).get("remote"))
    if not achado:
        raise crew.Fail("repo", "o remote de %s não é do GitHub" % repo)
    return achado


def principal(repo):
    return do_repo(repo).get("default_branch", "main")


def gh(*argumentos):
    try:
        saida = subprocess.run(["gh", *argumentos], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise crew.Fail("gh", str(e)) from e
    if saida.returncode != 0:
        raise crew.Fail("gh", (saida.stderr or saida.stdout).strip() or "exit %d" % saida.returncode)
    return saida.stdout


def ler_pr(repo, numero):
    return json.loads(gh("pr", "view", str(numero), "--repo", repositorio(repo), "--json", regras.CAMPOS))


def workers_da_pr(repo, numero):
    marca = re.compile(r"#%d\b" % numero)
    return [m["name"] for m in crew.workers() if m["repo"] == repo and m.get("type") != vigia().TIPO and marca.search(m.get("done_when", ""))
            and not os.path.exists(m["report"])]


def cmd_prs(a):
    abertas = json.loads(gh("pr", "list", "--repo", repositorio(a.repo), "--state", "open", "--limit", "100", "--json", regras.CAMPOS))
    prs = [regras.situacao(a.repo, pr, workers_da_pr(a.repo, pr["number"]), principal(a.repo)) for pr in sorted(abertas, key=lambda pr: pr["number"])]
    lote = [pr["number"] for pr in prs if pr["passo"] == "precisa de prova" and pr["acao"] == regras.ACOES["precisa de prova"]][:5]
    return dict(ok=True, repo=a.repo, prs=prs, lote=lote)


def decidir(a):
    return regras.decidir(a.repo, ler_pr(a.repo, a.numero), repositorio(a.repo), principal(a.repo))


def cmd_pode(a):
    return dict(ok=True, **decidir(a))


def dormir(segundos):
    time.sleep(segundos)


def trava_do_rerun(repo, numero):
    return os.path.join(pasta(), "rerun-%s-%d.lock" % (repo, numero))


def tentativa(repo, run):
    return json.loads(gh("run", "view", run, "--repo", repositorio(repo), "--json", "attempt,status"))


def esperar_o_rerun(repo, run, antes):
    for _ in range(LIMITE_DO_RERUN // ESPERA_DO_RERUN):
        dormir(ESPERA_DO_RERUN)
        agora = tentativa(repo, run)
        if agora.get("attempt", 0) > antes and agora.get("status") == "completed":
            return
    raise crew.Fail("rerun", "o run %s do Registro da PR não terminou em %d min" % (run, LIMITE_DO_RERUN // 60))


def rerodar(repo, decisao):
    run, numero = decisao["rerun"], decisao["number"]
    if not run:
        raise crew.Fail("rerun", "o run vermelho antigo do Registro da PR #%d não tem link de run: avise o chief" % numero)
    os.makedirs(pasta(), exist_ok=True)
    with open(trava_do_rerun(repo, numero), "a+b") as trava:
        if not crew.module("crew_fila").tentar_travar(trava):
            raise crew.Fail("rerun", "outro rerun do Registro da PR #%d está em curso: espere" % numero)
        antes = tentativa(repo, run).get("attempt", 0)
        gh("run", "rerun", run, "--repo", repositorio(repo))
        crew.emit("secondmate_rerun", os.environ.get("CREW_AGENT_NAME") or "secondmates", repo=repo, number=numero, run=run)
        esperar_o_rerun(repo, run, antes)


def cmd_mesclar(a):
    decisao = decidir(a)
    for _ in range(VOLTAS_DO_RERUN):
        if decisao["passo"] != "Registro velho":
            break
        rerodar(a.repo, decisao)
        decisao = decidir(a)
    if not decisao["pode"]:
        return dict(ok=False, mesclada=False, **decisao)
    gh(*decisao["comando"][1:])
    crew.emit("secondmate_mesclou", os.environ.get("CREW_AGENT_NAME") or "secondmates", repo=a.repo, number=a.numero,
              head=decisao["head"], atencao=decisao["atencao"])
    return dict(ok=True, mesclada=True, **decisao)


def carta(repo):
    with open(os.path.join(AQUI, "secondmate-carta.md"), encoding="utf-8") as f:
        texto = f.read()
    prova = PROVAS[repo].replace("{home}", crew.posix(crew.ROOT)).replace("{", "{{").replace("}", "}}")
    return texto.replace("{prova}", prova).replace("{state}", crew.posix(crew.STATE))


def abrir(repo, a):
    tarefa = "secondmate-" + datetime.datetime.now().strftime("%m%d-%H%M")
    pedido = types.SimpleNamespace(repo=repo, task=tarefa, type=vigia().TIPO, model=None, request=a.pedido or PEDIDO.format(repo=repo), request_file=None,
                                   done=PRONTO, context=None, frente=None, host="local", da_fila=True, start_timeout=120, prompt_timeout=30,
                                   dry_run=a.dry_run)
    crew.BRIEF = carta(repo)
    try:
        aberto = crew.cmd_spawn(pedido)
    except crew.Fail as e:
        return dict(ok=False, step=e.step, error=e.error)
    return dict(ok=True, name=aberto["name"], pane=aberto.get("pane"), dry_run=a.dry_run)


def projetos(a):
    pedidos = a.repos or list(vigia().PROJETOS)
    fora = [repo for repo in pedidos if repo not in vigia().PROJETOS]
    if fora:
        raise crew.Fail("repo", "sem secondmate para %s (há para %s)" % (", ".join(fora), ", ".join(vigia().PROJETOS)))
    return pedidos


def vigia_vivo():
    visto = crew.file_state(batimento())
    return bool(visto) and time.time() - visto.get("t", 0) < ESPERA_DO_BATIMENTO and visto


def iniciar_vigia():
    vivo = vigia_vivo()
    if vivo:
        return dict(ja_rodando=True, pid=vivo["pid"])
    os.makedirs(pasta(), exist_ok=True)
    log = open(os.path.join(pasta(), "vigia.log"), "a", encoding="utf-8")
    extra = dict(creationflags=0x08000000 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)
    processo = subprocess.Popen([sys.executable, os.path.abspath(__file__), "vigiar"], cwd=crew.ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, **extra)
    return dict(pid=processo.pid, log=crew.posix(os.path.join(pasta(), "vigia.log")))


def cmd_ligar(a):
    no_ar = vigia().de_cada_projeto()
    feitos = {}
    for repo in projetos(a):
        meta = no_ar.get(repo)
        if meta and crew.worker_state(meta) != "gone":
            feitos[repo] = dict(ok=True, ja_no_ar=meta["name"])
        elif meta:
            feitos[repo] = dict(ok=False, caido=meta["name"], conserto="python scripts/crew.py retomar %s" % meta["name"])
        else:
            feitos[repo] = abrir(repo, a)
    resposta = dict(ok=all(feito["ok"] for feito in feitos.values()), secondmates=feitos)
    if not a.dry_run:
        resposta["vigia"] = iniciar_vigia()
    return resposta


def parar_vigia():
    vivo = vigia_vivo()
    if not vivo:
        return dict(parado=False, motivo="o vigia não estava rodando")
    try:
        os.kill(vivo["pid"], signal.SIGTERM)
    except OSError as e:
        return dict(parado=False, motivo=str(e))
    os.remove(batimento())
    return dict(parado=True, pid=vivo["pid"])


def fechar_um(nome):
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return crew.cmd_close(types.SimpleNamespace(name=nome, force=True)), None
    except crew.Fail as e:
        return None, e.error


def cmd_desligar(a):
    fechados, falhas = {}, {}
    for repo, meta in vigia().de_cada_projeto().items():
        if repo in projetos(a):
            feito, erro = fechar_um(meta["name"])
            (falhas if erro else fechados)[repo] = erro or feito
    sobra = [repo for repo in vigia().de_cada_projeto() if repo in vigia().PROJETOS]
    return dict(ok=not falhas, fechados=fechados, falhas=falhas, vigia=parar_vigia() if not sobra else dict(parado=False, motivo="ainda há secondmates no ar: " + ", ".join(sobra)))


def cmd_estado(a):
    no_ar = {repo: dict(name=meta["name"], estado=crew.worker_state(meta), pane=meta.get("pane")) for repo, meta in vigia().de_cada_projeto().items()}
    return dict(ok=True, secondmates=no_ar, vigia=vigia_vivo() or dict(rodando=False))


def bater():
    os.makedirs(pasta(), exist_ok=True)
    crew.write_text(batimento(), json.dumps(dict(pid=os.getpid(), t=time.time(), at=crew.now())))


def uma_rodada():
    try:
        if not crew.watcher_alive():
            crew.sync_remote()
        return vigia().rodada()
    except (crew.Fail, OSError, ValueError) as e:
        return dict(ok=False, step=getattr(e, "step", "vigia"), error=getattr(e, "error", str(e)))


def cmd_vigiar(a):
    if a.uma_vez:
        return uma_rodada()
    os.makedirs(pasta(), exist_ok=True)
    with open(os.path.join(pasta(), "vigiar.lock"), "a+b") as trava:
        if not crew.module("crew_fila").tentar_travar(trava):
            return dict(ok=True, ja_rodando=True)
        while True:
            bater()
            feito = uma_rodada()
            if feito.get("novos") or not feito.get("ok"):
                print(json.dumps(dict(feito, at=crew.now()), ensure_ascii=False), flush=True)
            time.sleep(a.cada)


def registrar(sub):
    s = sub.add_parser("ligar", help="abre os secondmates que faltam e o vigia")
    s.add_argument("repos", nargs="*")
    s.add_argument("--pedido", help="o que o chief quer deste secondmate (padrão: cuidar das PRs do projeto)")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_ligar)
    s = sub.add_parser("desligar", help="fecha os secondmates e para o vigia")
    s.add_argument("repos", nargs="*")
    s.set_defaults(fn=cmd_desligar)
    sub.add_parser("estado", help="quem está no ar").set_defaults(fn=cmd_estado)
    s = sub.add_parser("vigiar", help="o vigia sem modelo")
    s.add_argument("--uma-vez", action="store_true", help="uma rodada só")
    s.add_argument("--cada", type=int, default=20, help="segundos entre rodadas")
    s.set_defaults(fn=cmd_vigiar)
    s = sub.add_parser("prs", help="cada PR aberta, o passo e o que fazer")
    s.add_argument("repo")
    s.set_defaults(fn=cmd_prs)
    for nome, fn in (("pode-mesclar", cmd_pode), ("mesclar", cmd_mesclar)):
        s = sub.add_parser(nome)
        s.add_argument("repo")
        s.add_argument("numero", type=int)
        s.set_defaults(fn=fn)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    registrar(p.add_subparsers(dest="cmd", required=True))
    a = p.parse_args()
    try:
        resultado = a.fn(a)
    except crew.Fail as e:
        resultado = dict(ok=False, step=e.step, error=e.error)
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    sys.exit(0 if resultado.get("ok") else 1)


if __name__ == "__main__":
    main()
