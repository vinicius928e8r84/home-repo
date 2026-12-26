import fcntl
import json
import os
import re
import subprocess
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

PASTA = Path("~/video-dados/persona/seu-dia").expanduser()
PAGINA = Path("~/video-dados/links-do-dono/pagina").expanduser()
AVISO = "import sys, conversa; conversa.por_na_caixa(sys.argv[1])"
VELHA = timedelta(minutes=3)
RESPOSTAS = {"vir": "Pode vir todo dia assim", "mudar": "Quero mudar algo"}
VOZ = Path("~/worktrees/home-repo-voz-rotina").expanduser()
FORTALEZA = ZoneInfo("America/Fortaleza")
SEMANA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
IDENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}")
FEITO = {
    "guardar": "guardada",
    "descartar": "descartada",
    "sim": "sim",
    "nao": "nao",
}
JA = {
    "guardada": "Guardada como rascunho.",
    "sim": "Você aprovou.",
    "nao": "Você recusou.",
}


def _montada(arquivo):
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        date.fromisoformat(dados["dia"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return dados if "resumo" in dados else None


def _ler(pasta):
    arquivos = sorted(pasta.glob("????-??-??.json"), reverse=True)
    return next(filter(None, map(_montada, arquivos)), None)


def _lista(itens, vazio="Nada."):
    return (
        f"<ul>{''.join(f'<li>{item}</li>' for item in itens)}</ul>"
        if itens
        else f"<p>{vazio}</p>"
    )


def _recolhida(itens, a_vista=5):
    resto = itens[a_vista:]
    if not resto:
        return _lista(itens)
    return f"{_lista(itens[:a_vista])}<details><summary>Mais {len(resto)}</summary>{_lista(resto)}</details>"


def _resumo(resumo, titulo):
    decidiu = [
        f"{escape(i['pergunta'])} <b>{escape(i['resposta'])}</b>"
        for i in resumo["decidiu"]
    ]
    andou = [
        f"<b>{escape(i['frente'])}.</b> {escape(i['texto'])}" for i in resumo["andou"]
    ]
    aberto = [escape(i["texto"]) for i in resumo["aberto"]]
    fora = (
        f'<p class="nota">{resumo["fora"]} itens ficaram de fora por falarem de dinheiro, senha ou assunto pessoal.</p>'
        if resumo["fora"]
        else ""
    )
    return (
        f"<h2>{titulo}</h2>"
        f"<h3>O que você decidiu</h3>{_recolhida(decidiu)}"
        f"<h3>O que andou</h3>{_recolhida(andou)}"
        f"<h3>O que ficou aberto para você</h3>{_lista(aberto)}{fora}"
    )


def _mudanca(item):
    if not item["url"].startswith("https://github.com/"):
        return escape(item["texto"])
    return f'<a href="{escape(item["url"])}">{escape(item["texto"])}</a>'


def _projetos(projetos):
    blocos = "".join(
        f"<details><summary>{escape(p['nome'])} ({len(p['mudancas'])})</summary>{_lista([_mudanca(m) for m in p['mudancas']])}</details>"
        for p in projetos
    )
    return f"<h2>O que mudou nos projetos</h2>{blocos or '<p>Nada foi mesclado.</p>'}"


def _escolha(item, parado, botoes):
    if item["estado"] != parado:
        return f'<p class="nota">{escape(JA.get(item["estado"], item["estado"]))}</p>'
    ident = escape(item["id"])
    toques = "".join(
        f'<button type="button" data-acao="{acao}" data-id="{ident}">{rotulo}</button>'
        for acao, rotulo in botoes
    )
    return f'<div class="botoes">{toques}</div><p class="nota" role="status"></p>'


def _ideia(ideia):
    origem = (
        f'<p class="nota">Veio de: «{escape(ideia["de"])}»</p>'
        if ideia.get("de")
        else ""
    )
    return (
        f'<p class="texto" lang="en">{escape(ideia["en"])}</p>'
        f'<p class="rotulo">Em português</p><p class="texto pt">{escape(ideia["pt"])}</p>{origem}'
        f"{_escolha(ideia, 'nova', (('guardar', 'Guardar para depois'), ('descartar', 'Descartar')))}"
    )


def _aprendizado(item):
    return (
        f'<p>{escape(item["regra"])}</p><p class="nota">Você disse: «{escape(item["frase"])}»</p>'
        f"{_escolha(item, 'proposta', (('sim', 'Sim'), ('nao', 'Não')))}"
    )


def _voz(dados):
    ideias = [i for i in dados.get("ideias", []) if i["estado"] != "descartada"][:3]
    return (
        f"<h2>Ideias de post</h2>{_lista([_ideia(i) for i in ideias], 'Ainda não há.')}"
        f"<h2>O que aprendi com você</h2>{_lista([_aprendizado(i) for i in dados.get('aprendi', [])[:3]], 'Ainda não há.')}"
    )


def _gancho(gancho):
    fonte = "Post que você salvou" if gancho["tipo"] == "bookmark" else "Assunto quente no X"
    links = " · ".join(f'<a href="{escape(link)}">post {n}</a>' for n, link in enumerate(gancho["links"], 1))
    quando = date.fromisoformat(gancho["data"])
    return f'<p class="texto">{escape(gancho["pergunta"])}</p><p class="nota">{fonte}, {quando:%d/%m} · {links}</p>'


def _ganchos(dados, hoje):
    valem = [g for g in dados.get("ganchos", []) if g["validade"] >= hoje.isoformat()]
    return f"<h2>Do seu X</h2>{_lista([_gancho(g) for g in valem])}" if valem else ""


def _rodape(fontes):
    linhas = [
        f"<b>{escape(f['nome'])}:</b> {f['veio']} de {f['de']} · {escape(f['nota'])}"
        for f in fontes
    ]
    return f'<footer><h2>De onde veio</h2>{_lista(linhas)}<p><a href="/coletor">Ver o painel do coletor</a></p></footer>'


def _ja_quer(pasta):
    arquivo = pasta / "veredito.jsonl"
    return arquivo.exists() and '"acao": "vir"' in arquivo.read_text(encoding="utf-8")


def _decide(dia, ja_quer):
    ident = dia.isoformat()
    toques = "".join(
        f'<button type="button" data-acao="{acao}" data-id="{ident}">{rotulo}</button>'
        for acao, rotulo in RESPOSTAS.items()
        if not (ja_quer and acao == "vir")
    )
    pergunta = (
        "Você pediu para vir todo dia assim."
        if ja_quer
        else "É isto que você quer receber todo dia? Nada é ligado sem o seu toque."
    )
    return (
        f"<h2>O que você decide</h2><ul><li><p>{pergunta}</p>"
        '<label>O que mudar<textarea rows="3" maxlength="2000"></textarea></label>'
        f'<div class="botoes">{toques}</div><p class="nota" role="status"></p></li></ul>'
    )


def _titulo(dados, dia):
    ontem = date.fromisoformat(dados.get("referente", dados["dia"]))
    if ontem == dia:
        return "Resumo do dia"
    return f"Resumo de ontem, {SEMANA[ontem.weekday()]} {ontem:%d/%m}"


def _corpo(dados, hoje, ja_quer):
    if dados is None:
        return '<h1>Seu dia</h1><p class="alerta">A página ainda não foi montada.</p>'
    dia = date.fromisoformat(dados["dia"])
    aviso = (
        ""
        if dia == hoje
        else f'<p class="alerta">A página de hoje não foi montada. Esta é a de {dia:%d/%m}.</p>'
    )
    ate = f'<p class="nota">Atualizada às {escape(dados["atualizado"][11:16])} (Fortaleza).</p>'
    return (
        f"<h1>Seu dia: {SEMANA[dia.weekday()]}, {dia:%d/%m}</h1>{aviso}{ate}"
        f"{_resumo(dados['resumo'], _titulo(dados, dia))}{_projetos(dados['projetos'])}"
        f"{_voz(dados)}{_ganchos(dados, hoje)}{_rodape(dados['rodape'])}{_decide(dia, ja_quer)}"
    )


def _atualizar(pasta, agora, rodar):
    dados = _ler(pasta)
    if not dados or dados["dia"] != agora.astimezone(FORTALEZA).date().isoformat():
        return dados, ""
    if agora - datetime.fromisoformat(dados["atualizado"]) <= VELHA:
        return dados, ""
    try:
        feito = rodar(
            ["python3", "-B", "-m", "scripts.coletor.seu_dia"],
            cwd=Path(__file__).parents[2],
            capture_output=True,
            text=True,
            timeout=60,
        )
        falhou = feito.returncode != 0
    except (OSError, subprocess.TimeoutExpired):
        falhou = True
    aviso = (
        '<p class="alerta">Não consegui atualizar agora. Veja a hora abaixo.</p>'
        if falhou
        else ""
    )
    return _ler(pasta), aviso


def _barra(pasta):
    arquivo = pasta / "barra.txt"
    url = arquivo.read_text(encoding="utf-8").strip() if arquivo.exists() else ""
    return (
        f'<script src="{escape(url)}" defer></script>'
        if url.startswith("https://")
        else ""
    )


def responder(pasta, agora, rodar=subprocess.run):
    dados, aviso = _atualizar(pasta, agora, rodar)
    html = (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Seu dia</title><link rel="stylesheet" href="/coletor/dia.css">'
        '<script src="/coletor/dia.js" defer></script>'
        f"{_barra(pasta)}</head><body>"
        f'<p><a href="/">Voltar</a></p>{aviso}{_corpo(dados, agora.astimezone(FORTALEZA).date(), _ja_quer(pasta))}</body></html>'
    )
    return 200, "text/html; charset=utf-8", html.encode()


def _frase(codigo, frase):
    return (
        codigo,
        "application/json; charset=utf-8",
        json.dumps({"frase": frase}, ensure_ascii=False).encode(),
    )


def _ja_feito(pasta, acao, ident):
    dados = _ler(pasta) or {}
    itens = dados.get("ideias", []) + dados.get("aprendi", [])
    return any(item["id"] == ident and item["estado"] == FEITO[acao] for item in itens)


def _rodar_voz(rodar, acao, ident):
    try:
        feito = rodar(
            ["python3", "-m", "scripts.aprender.seu_dia", acao, ident],
            cwd=VOZ,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _frase(409, "Não consegui guardar agora. Tente de novo.")
    linhas = (feito.stdout or feito.stderr or "").strip().splitlines()
    if feito.returncode == 0:
        return _frase(200, linhas[-1] if linhas else "Feito.")
    return _frase(409, linhas[-1] if linhas else "Não consegui guardar agora.")


def _veredito(rodar, pedido, pasta):
    acao, dia = pedido["acao"], pedido["id"]
    texto = " ".join(str(pedido.get("texto") or "").split())[:2000]
    if acao == "mudar" and not texto:
        return _frase(400, "Escreva o que mudar.")
    linha = json.dumps(
        {"dia": dia, "acao": acao, "texto": texto if acao == "mudar" else ""},
        ensure_ascii=False,
    )
    arquivo = pasta / "veredito.jsonl"
    if arquivo.exists() and linha in arquivo.read_text(encoding="utf-8").splitlines():
        return _frase(200, "Já estava feito.")
    detalhe = f": {texto}" if acao == "mudar" else ""
    aviso = f"[mesa] o dono respondeu no «Seu dia» de {dia}: {RESPOSTAS[acao]}{detalhe}"
    try:
        falhou = (
            rodar(
                ["python3", "-B", "-c", AVISO, aviso],
                cwd=PAGINA,
                capture_output=True,
                text=True,
                timeout=30,
            ).returncode
            != 0
        )
    except (OSError, subprocess.TimeoutExpired):
        falhou = True
    if falhou:
        return _frase(409, "Não consegui avisar. Toque de novo.")
    with open(
        arquivo, "a", encoding="utf-8", opener=lambda c, m: os.open(c, m, 0o600)
    ) as saida:
        saida.write(linha + "\n")
    return _frase(200, "Recebido.")


def _valido(acao, ident):
    return (
        (acao in FEITO or acao in RESPOSTAS)
        and isinstance(ident, str)
        and bool(IDENT.fullmatch(ident))
    )


def agir(pedido, rodar=subprocess.run, pasta=PASTA):
    acao, ident = pedido.get("acao"), pedido.get("id")
    if not _valido(acao, ident):
        return _frase(400, "Pedido inválido.")
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(pasta / ".toque", "w", encoding="utf-8") as tranca:
        fcntl.flock(tranca, fcntl.LOCK_EX)
        if acao in RESPOSTAS:
            return _veredito(rodar, pedido, pasta)
        if _ja_feito(pasta, acao, ident):
            return _frase(200, "Já estava feito.")
        return _rodar_voz(rodar, acao, ident)
