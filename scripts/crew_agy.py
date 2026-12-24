import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import tempfile
import threading
import time

try:
    from scripts import agy_contas
except ModuleNotFoundError:
    import agy_contas

Fail = None
crew = None

PREFIXO = "agy/"
TENTATIVAS = 3
ERRO_PASSAGEIRO = "invalid model selection"
BATIDA = 30


def eh_agy(modelo):
    return modelo.startswith(PREFIXO)


def pedido_do_worker(meta, contexto):
    return ("# Pedido\n\n%s\n%s\n## Pronto quando\n\n%s\n\nTrabalhe em %s. Sua última mensagem é o relatório final: diga o que fez e o que verificou.\n"
            % (meta["request"], contexto, meta["done_when"], meta["worktree"]))


def comando(meta):
    pasta = os.path.dirname(meta["state_file"])
    caminhos = [sys.executable, os.path.abspath(__file__), meta["state_file"], pasta, meta["worktree"], os.path.join(pasta, "pedido.md")]
    interpretador, script, estado_, pasta_, worktree, pedido = (shlex.quote(crew.posix(c)) for c in caminhos)
    return "%s %s --estado %s --pasta %s --worktree %s --modelo %s --pedido %s" % (
        interpretador, script, estado_, pasta_, worktree, shlex.quote(meta["model"][len(PREFIXO):]), pedido)


def subir(meta, contexto, espera):
    pasta = os.path.dirname(meta["state_file"])
    crew.write_text(os.path.join(pasta, "pedido.md"), pedido_do_worker(meta, contexto))
    pane = crew.module("crew_retomada").abrir_painel(meta, comando(meta))
    prazo = time.time() + espera
    while crew.file_state(meta["state_file"]).get("state") != "working":
        if time.time() > prazo:
            raise Fail("agent", "o agy não começou em %ds" % espera)
        time.sleep(1)
    return pane


def agora():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def gravar(caminho, texto):
    pasta = os.path.dirname(caminho)
    fd, temp = tempfile.mkstemp(dir=pasta)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(texto)
    os.replace(temp, caminho)


def estado(caminho, nome, turnos, pid=None):
    gravar(caminho, json.dumps(dict(state=nome, turns=turnos, at=agora(), beat=agora(), pid=pid, outcome=None)))


def linha_result(linha):
    try:
        evento = json.loads(linha)
    except ValueError:
        return None
    return evento if isinstance(evento, dict) and evento.get("event") == "result" else None


def uma_vez(args, saida, casa):
    argv = [os.path.join(casa, "bin", "agy"), "-p", "Leia o arquivo %s e siga-o." % args.pedido, "--model", args.modelo,
            "--dangerously-skip-permissions", "--add-dir", args.worktree, "--output-format", "stream-json"]
    proc = subprocess.Popen(argv, cwd=args.worktree, env=agy_contas.ambiente(casa), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8")
    final = None
    erros = []
    for linha in proc.stdout:
        erro = agy_contas.erro_da_linha(linha)
        if erro:
            erros.append(erro)
        saida.write(linha)
        saida.flush()
        print(linha.rstrip()[:300], flush=True)
        final = linha_result(linha) or final
        estado(args.estado, "working", 0, os.getpid())
    proc.stdout.close()
    proc.wait()
    return final, "".join(erros)


def texto_do_relatorio(final):
    corpo = ((final or {}).get("result") or {}).get("response")
    return corpo if isinstance(corpo, str) and corpo.strip() else "O agy terminou sem uma resposta final legível; veja saida.jsonl nesta pasta.\n"


def passageiro(final):
    resultado = (final or {}).get("result") or {}
    return resultado.get("status") == "ERROR" and ERRO_PASSAGEIRO in json.dumps(resultado)


def bater(args, parar):
    while not parar.wait(BATIDA):
        estado(args.estado, "working", 0, os.getpid())


def rodar(args):
    estado(args.estado, "working", 0, os.getpid())
    parar = threading.Event()
    batedor = threading.Thread(target=bater, args=(args, parar), daemon=True)
    batedor.start()
    codigo = 0
    final = None
    with open(os.path.join(args.pasta, "saida.jsonl"), "a", encoding="utf-8") as saida:
        for _ in range(TENTATIVAS):
            try:
                final = agy_contas.executar(lambda casa: uma_vez(args, saida, casa))
            except agy_contas.SemCota as erro:
                codigo = 3
                final = {"result": {"response": str(erro)}}
            if not passageiro(final):
                break
    parar.set()
    batedor.join()
    gravar(os.path.join(args.pasta, "report.md"), texto_do_relatorio(final))
    estado(args.estado, "idle", 1)
    return codigo


def main(argv=None):
    p = argparse.ArgumentParser()
    for nome in ("estado", "pasta", "worktree", "modelo", "pedido"):
        p.add_argument("--" + nome, required=True)
    return rodar(p.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
