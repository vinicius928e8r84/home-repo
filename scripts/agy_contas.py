import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

CONTAS = (os.path.expanduser("~/agy-home"), os.path.expanduser("~/.local/share/crew/agy-2"))
ESTADO = Path(__file__).resolve().parents[1] / "state" / "crew"


class SemCota(RuntimeError):
    pass


def ambiente(casa):
    env = dict(os.environ, HOME=casa)
    if casa == CONTAS[1]:
        env["SSH_CONNECTION"] = "1"
    elif casa == CONTAS[0]:
        env.pop("SSH_CONNECTION", None)
    return env


def prazo(erro):
    if not re.search(r"RESOURCE_EXHAUSTED|\b429\b|Individual quota reached", erro):
        return None
    reset = re.search(r"Resets in\s+(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", erro, re.IGNORECASE)
    if not reset or not any(reset.groups()):
        return 0
    h, m, s = map(int, reset.groups("0"))
    return time.time() + h * 3600 + m * 60 + s


def marca(casa):
    pasta = Path(os.environ.get("CREW_STATE_DIR") or ESTADO)
    return pasta / f"agy-{CONTAS.index(casa) + 1}.reset"


def volta(casa):
    try:
        return float(marca(casa).read_text())
    except (FileNotFoundError, ValueError):
        return 0


def registrar(casa, ate):
    if ate and casa in CONTAS:
        arquivo = marca(casa)
        arquivo.parent.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(str(ate))


def executar(tentar, fixa=None):
    prazos = []
    for casa in (fixa,) if fixa else CONTAS:
        ate = volta(casa) if casa in CONTAS else 0
        if ate <= time.time():
            valor, erro = tentar(casa)
            ate = prazo(erro)
            if ate is None:
                return valor
            registrar(casa, ate)
        prazos.append(ate)
    hora = datetime.fromtimestamp(min(prazos)).astimezone().strftime("%d/%m %H:%M:%S %Z") if all(prazos) else "não informada"
    onde = "nas duas contas" if len(prazos) == 2 else "na conta fixada"
    raise SemCota(f"Gemini sem cota {onde}; próxima volta: {hora}")


def evento_da_linha(linha):
    if linha.startswith("AGY_ERROR:"):
        return {"error": linha}
    try:
        evento = json.loads(linha)
    except ValueError:
        return {}
    return evento if isinstance(evento, dict) else {}


def ler_saida(linhas):
    final = None
    erros = []
    for linha in linhas:
        evento = evento_da_linha(linha)
        if evento.get("event") == "result":
            final = evento
        if evento.get("error"):
            erros.append(str(evento["error"]))
    resultado = (final or {}).get("result") or {}
    if resultado.get("status") == "SUCCESS":
        return final, ""
    erros.append(str(resultado.get("error") or ""))
    return final, "\n".join(erros)


def neon(pasta, rodar, fixa=None, arquivos=("notas.json",)):
    def limpar():
        for nome in arquivos:
            (pasta / nome).unlink(missing_ok=True)

    def tentativa(casa):
        limpar()
        with (pasta / "rodada.jsonl").open("w+", encoding="utf-8", errors="replace") as log:
            codigo = rodar(casa, log)
            log.seek(0)
            _, erro = ler_saida(log)
        return codigo, erro

    try:
        return executar(tentativa, fixa)
    except SemCota:
        limpar()
        raise
