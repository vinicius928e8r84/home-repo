import json
import subprocess
from datetime import UTC, datetime, timedelta

from scripts.coletor import guarda, seu_dia
from scripts.coletor.seu_dia_pagina import AVISO, PAGINA, VOZ

CHAMA = "import sys, pathlib; from scripts.aprender import modelo; print(modelo.perguntar(pathlib.Path(sys.argv[1]), sys.argv[2], sys.stdin.read()))"
PEDIDO = (
    "Para cada mudança abaixo escreva uma frase curta, em português simples, para quem não programa, "
    "dizendo o que mudou. Use só o que está no título e no texto e não invente. "
    'Responda só com um JSON {"chave": "frase"}.\n\n'
)
ERROS = (
    OSError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    subprocess.SubprocessError,
)


def _perguntar(pasta, dia, pedido):
    return subprocess.run(
        ["python3", "-B", "-c", CHAMA, str(pasta), dia],
        input=pedido,
        cwd=VOZ,
        capture_output=True,
        text=True,
        check=True,
        timeout=960,
    ).stdout


def _avisar(texto):
    try:
        subprocess.run(
            ["python3", "-B", "-c", AVISO, texto], cwd=PAGINA, check=True, timeout=30
        )
    except ERROS:
        return False
    return True


def _boas(resposta, faltam):
    escritas = json.loads(resposta[resposta.find("{") : resposta.rfind("}") + 1])
    return {
        chave: " ".join(frase.split())
        for chave, frase in escritas.items()
        if chave in faltam
        and isinstance(frase, str)
        and len(frase) <= 200
        and not seu_dia.SENSIVEL.search(frase)
    }


def escrever_frases(pasta, dia, prs, perguntar):
    arquivo, marca = pasta / "frases.json", pasta / "frases-dia.txt"
    frases = seu_dia._ler(arquivo, {})
    todas = {f"{pr['repository']['name']}#{pr['number']}": pr for pr in prs}
    faltam = {chave: pr for chave, pr in todas.items() if chave not in frases}
    if not faltam or seu_dia._ler(marca, "") == dia.isoformat():
        return
    guarda.trocar(marca, json.dumps(dia.isoformat()))
    pedido = PEDIDO + json.dumps(
        {
            chave: {"titulo": pr["title"], "texto": (pr.get("body") or "")[:500]}
            for chave, pr in faltam.items()
        },
        ensure_ascii=False,
    )
    novas = _boas(perguntar(pasta, dia.isoformat(), pedido), faltam)
    guarda.trocar(
        arquivo, json.dumps(frases | novas, ensure_ascii=False, indent=1) + "\n"
    )


def _faltando(pasta, dia):
    dados = seu_dia._ler(pasta / f"{dia.isoformat()}.json", {})
    faltas = [
        nome
        for chave, nome in (("ideias", "as ideias"), ("aprendi", "o que aprendi"))
        if chave not in dados
    ]
    if any(fonte["nome"] == "Coletor" for fonte in dados.get("rodape", [])):
        faltas.append("a leitura do coletor")
    return faltas


def _texto(dia, hora, faltas, seguida):
    if faltas:
        return f"[mesa] «Seu dia» de {dia:%d/%m} ({hora}): a rodada automática falhou em {', '.join(faltas)}."
    if seguida:
        return f"[mesa] «Seu dia» de {dia:%d/%m}, pronta às {hora}: duas noites seguidas sem falha, automação provada."
    return f"[mesa] «Seu dia» de {dia:%d/%m}: primeira noite sem falha, pronta às {hora} (Fortaleza)."


def _anotar(pasta, agora, faltas, avisar):
    arquivo = pasta / "noites.jsonl"
    local = agora.astimezone(seu_dia.FORTALEZA)
    dia, hora = local.date(), f"{local:%H:%M}"
    hoje, ontem = dia.isoformat(), (dia - timedelta(days=1)).isoformat()
    noites = {n["dia"]: n for n in seu_dia._ler(arquivo, [])}
    provado = any(n.get("provado") for n in noites.values())
    seguida = noites.get(ontem, {}).get("faltou") == []
    noites[hoje] = {"dia": hoje, "hora": hora, "faltou": faltas}
    if seguida and not faltas and not provado:
        noites[hoje]["provado"] = True
    calada = provado and not faltas
    entregue = calada or avisar(_texto(dia, hora, faltas, seguida))
    if not entregue:
        noites[hoje].pop("provado", None)
    guarda.trocar(arquivo, "".join(json.dumps(n) + "\n" for n in noites.values()))
    return 0 if entregue else 1


def noite(pasta, agora, perguntar=_perguntar, avisar=_avisar):
    dia = agora.astimezone(seu_dia.FORTALEZA).date()
    ontem = dia - timedelta(days=1)
    faltas = []
    try:
        escrever_frases(pasta, dia, seu_dia.mescladas(ontem), perguntar)
    except ERROS:
        faltas.append("as frases das mudanças")
    try:
        seu_dia.gravar(pasta, dia, seu_dia.montar(pasta, dia, ontem, agora))
    except ERROS:
        faltas.append("a página")
    return _anotar(pasta, agora, faltas + _faltando(pasta, dia), avisar)


if __name__ == "__main__":
    raise SystemExit(noite(seu_dia.PASTA, datetime.now(UTC)))
