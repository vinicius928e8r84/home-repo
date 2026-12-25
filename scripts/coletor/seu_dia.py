import argparse
import json
import re
import subprocess
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import guarda

PASTA = Path("~/video-dados/persona/seu-dia").expanduser()
MESA = Path("~/video-dados/links-do-dono").expanduser()
RESPOSTAS = Path("~/home-repo/state/crew/_mesa/respostas-do-dono.jsonl").expanduser()
ESTADO = Path(
    "~/video-dados/mapa-conteudo/painel-coletor/estado/estado.json"
).expanduser()
ZAP = Path("~/video-dados/mapa-conteudo/whatsapp-web").expanduser()
FORTALEZA = ZoneInfo("America/Fortaleza")
PARADO = timedelta(hours=1)
PRECO = (
    r"US\$|R\$|€|\beuros?\b|\d\s*reais\b|\bpor m[êe]s\b|\bd[óo]lar|saldo|fatura|boleto"
)
DINHEIRO = re.compile(PRECO, re.IGNORECASE)
SENSIVEL = re.compile(
    PRECO + r"|senha|token|sa[úu]de|m[ée]dic|rem[ée]dio|terapia|namor", re.IGNORECASE
)
CONTA = (
    "import json, casar, dados, fora; feitas, fora_da_pagina = dados.valendo(), fora.decisoes(); "
    "print(json.dumps([q['pergunta'] for q in dados.perguntas() "
    "if q['id'] not in feitas and not casar.caiu(q, fora_da_pagina)]))"
)
CONTA_ZAP = """
import json, painel
linhas = painel.linhas(painel.W / "diario-ultimo.txt")
ultimo = {l.split()[1]: l.split(" RESULTADO ", 1)[1].split()[0] for l in linhas if " RESULTADO " in l and l[0].isdigit()}
certas = [conversa for conversa, resultado in ultimo.items() if resultado == "ok"]
pedaco = sum(bool(painel.so_parte(conversa)) for conversa in certas)
curtas = sum(resultado in ("Curta", "Parcial", "Buraco") for resultado in ultimo.values())
print(json.dumps({"inteiras": len(certas) - pedaco, "parte": pedaco + curtas, "tentadas": len(ultimo)}))
"""
PREFIXO = re.compile(r"^\w+(\([^)]*\))?!?:\s*")


def _do_dia(hora, dia):
    return datetime.fromisoformat(hora).astimezone(FORTALEZA).date() == dia


def _sem_sensivel(itens):
    limpos = [item for item in itens if not SENSIVEL.search(" ".join(item.values()))]
    return limpos, len(itens) - len(limpos)


def _curto(texto, teto=180):
    texto = " ".join(texto.split())
    return texto if len(texto) <= teto else texto[:teto].rsplit(" ", 1)[0] + "…"


def decidiu(respostas, dia):
    ultimas = {
        r["id"]: r
        for r in respostas
        if r.get("tipo") == "resposta" and _do_dia(r["hora"], dia)
    }
    itens, fora = _sem_sensivel([
        {"pergunta": r["pergunta"], "resposta": r["resposta"]}
        for r in sorted(ultimas.values(), key=lambda r: r["hora"], reverse=True)
    ])
    return [
        {chave: _curto(valor) for chave, valor in item.items()} for item in itens
    ], fora


def andou(frentes, mudancas, dia):
    mexidas = {m["nome"] for m in mudancas if _do_dia(m["hora"], dia)}
    itens = [
        {"frente": f[0], "texto": re.split(r"(?<=[.!?])\s", f[1])[0]}
        for f in frentes
        if f[0] in mexidas and f[1]
    ]
    return _sem_sensivel(itens)


def aberto(perguntas, frentes):
    itens = [{"texto": pergunta} for pergunta in perguntas]
    itens += [
        {"texto": f"{f[0]}: {f[3]}"} for f in frentes if f[3] and f[3] != "Nada agora"
    ]
    return _sem_sensivel(itens)


def projetos(prs, frases):
    grupos = {}
    for pr in sorted(
        prs, key=lambda pr: (pr["repository"]["name"].lower(), pr["number"])
    ):
        nome = pr["repository"]["name"]
        titulo = PREFIXO.sub("", pr["title"])
        texto = frases.get(f"{nome}#{pr['number']}") or titulo[:1].upper() + titulo[1:]
        if DINHEIRO.search(f"{titulo} {texto}"):
            texto = "Mudança que fala de dinheiro, veja no GitHub."
        grupos.setdefault(nome, []).append({"texto": texto, "url": pr["url"]})
    return [{"nome": nome, "mudancas": mudancas} for nome, mudancas in grupos.items()]


def _entrou(item):
    return item["ultima_rodada"].startswith("hoje") and item["cor"] != "vermelho"


def _fonte(item):
    veio = _entrou(item)
    nota = item["entraram"] if veio else "falhou ou não rodou hoje"
    return {"nome": item["nome"], "veio": int(veio), "de": 1, "nota": nota}


def _whatsapp(zap, de):
    if zap is None:
        return {"nome": "WhatsApp", "veio": 0, "de": de, "nota": "não consegui contar"}
    falta = de - zap["inteiras"] - zap["parte"]
    nota = f"inteiras hoje; {zap['parte']} só em parte; {falta} não entraram ({de - zap['tentadas']} ainda sem tentativa)"
    return {"nome": "WhatsApp", "veio": zap["inteiras"], "de": de, "nota": nota}


def rodape(estado, agora, zap):
    if not estado or agora - datetime.fromisoformat(estado["atualizado"]) > PARADO:
        return [
            {"nome": "Coletor", "veio": 0, "de": 1, "nota": "sem leitura do painel"}
        ]
    return [_fonte(item) for item in estado["fontes"]] + [
        _whatsapp(zap, len(estado["conversas"]))
    ]


def contar_whatsapp(dia):
    log = ZAP / "diario-ultimo.txt"
    try:
        if datetime.fromtimestamp(log.stat().st_mtime, FORTALEZA).date() != dia:
            return {"inteiras": 0, "parte": 0, "tentadas": 0}
        saida = subprocess.run(
            ["python3", "-B", "-c", CONTA_ZAP],
            cwd=ZAP,
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return json.loads(saida.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def gravar(pasta, dia, chaves):
    arquivo = pasta / f"{dia.isoformat()}.json"
    with guarda.tranca(pasta):
        try:
            dados = json.loads(arquivo.read_text(encoding="utf-8"))
        except FileNotFoundError:
            dados = {}
        dados.update(chaves, dia=dia.isoformat())
        guarda.trocar(arquivo, json.dumps(dados, ensure_ascii=False, indent=1))


def _ler(caminho, vazio):
    try:
        texto = caminho.read_text(encoding="utf-8")
    except FileNotFoundError:
        return vazio
    if caminho.suffix == ".jsonl":
        return [json.loads(linha) for linha in texto.splitlines() if linha.strip()]
    return json.loads(texto)


def _gh(*argumentos):
    return subprocess.run(
        ["gh", *argumentos], capture_output=True, text=True, check=True, timeout=60
    ).stdout


def mescladas(dia):
    comeco = datetime.combine(dia, datetime.min.time(), FORTALEZA).astimezone(UTC)
    fim = comeco + timedelta(days=1, seconds=-1)
    periodo = f"{comeco:%Y-%m-%dT%H:%M:%SZ}..{fim:%Y-%m-%dT%H:%M:%SZ}"
    dono = _gh("api", "user", "--jq", ".login").strip()
    saida = _gh(
        "search",
        "prs",
        "--owner",
        dono,
        "--merged",
        "--merged-at",
        periodo,
        "--limit",
        "200",
        "--json",
        "repository,number,title,body,url",
    )
    return json.loads(saida)


def _perguntas_abertas():
    saida = subprocess.run(
        ["python3", "-B", "-c", CONTA],
        cwd=MESA / "pagina",
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    return json.loads(saida.stdout)


def _resumo(dia):
    respostas = _ler(RESPOSTAS, [])
    frentes = _ler(MESA / "frentes.json", [])
    partes = {
        "decidiu": decidiu(respostas, dia),
        "andou": andou(frentes, _ler(MESA / "frentes-mudancas.jsonl", []), dia),
        "aberto": aberto(_perguntas_abertas(), frentes),
    }
    resumo = {nome: itens for nome, (itens, _) in partes.items()}
    return {**resumo, "fora": sum(fora for _, fora in partes.values())}


def montar(pasta, dia, referente, agora):
    return {
        "atualizado": agora.astimezone(FORTALEZA).isoformat(timespec="seconds"),
        "referente": referente.isoformat(),
        "resumo": _resumo(referente),
        "projetos": projetos(mescladas(referente), _ler(pasta / "frases.json", {})),
        "rodape": rodape(_ler(ESTADO, None), agora, contar_whatsapp(dia)),
    }


def referente_de(pasta, dia):
    dados = _ler(pasta / f"{dia.isoformat()}.json", {})
    return date.fromisoformat(dados.get("referente", dia.isoformat()))


def main():
    argumentos = argparse.ArgumentParser(prog="seu_dia")
    argumentos.add_argument("--dia", type=date.fromisoformat)
    agora = datetime.now(UTC)
    dia = argumentos.parse_args().dia or agora.astimezone(FORTALEZA).date()
    chaves = montar(PASTA, dia, referente_de(PASTA, dia), agora)
    gravar(PASTA, dia, chaves)
    resumo = chaves["resumo"]
    print(
        f"{dia}: {len(resumo['decidiu'])} decisões, {len(resumo['andou'])} frentes, {len(resumo['aberto'])} abertos, "
        f"{sum(len(p['mudancas']) for p in chaves['projetos'])} mudanças, {resumo['fora']} de fora"
    )


if __name__ == "__main__":
    main()
