import fcntl
import json
import re
import subprocess
from datetime import date
from html import escape
from pathlib import Path
from zoneinfo import ZoneInfo

PASTA = Path("~/video-dados/persona/seu-dia").expanduser()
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


def _ler(pasta):
    arquivos = sorted(pasta.glob("????-??-??.json"))
    if not arquivos:
        return None
    try:
        dados = json.loads(arquivos[-1].read_text(encoding="utf-8"))
        date.fromisoformat(dados["dia"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return dados if "resumo" in dados else None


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


def _resumo(resumo):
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
        "<h2>Resumo do dia</h2>"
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
        f'<p class="texto">{escape(ideia["pt"])}</p>{origem}'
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


def _rodape(fontes):
    linhas = [
        f"<b>{escape(f['nome'])}:</b> {f['veio']} de {f['de']} · {escape(f['nota'])}"
        for f in fontes
    ]
    return f'<footer><h2>De onde veio</h2>{_lista(linhas)}<p><a href="/coletor">Ver o painel do coletor</a></p></footer>'


def _corpo(dados, hoje):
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
        f"{_resumo(dados['resumo'])}{_projetos(dados['projetos'])}{_voz(dados)}{_rodape(dados['rodape'])}"
    )


def responder(pasta, agora):
    html = (
        '<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>Seu dia</title><link rel="stylesheet" href="/coletor/dia.css">'
        '<script src="/coletor/dia.js" defer></script></head><body>'
        f'<p><a href="/">Voltar</a></p>{_corpo(_ler(pasta), agora.astimezone(FORTALEZA).date())}</body></html>'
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


def agir(pedido, rodar=subprocess.run, pasta=PASTA):
    acao, ident = pedido.get("acao"), pedido.get("id")
    if acao not in FEITO or not isinstance(ident, str) or not IDENT.fullmatch(ident):
        return _frase(400, "Pedido inválido.")
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(pasta / ".toque", "w", encoding="utf-8") as tranca:
        fcntl.flock(tranca, fcntl.LOCK_EX)
        if _ja_feito(pasta, acao, ident):
            return _frase(200, "Já estava feito.")
        return _rodar_voz(rodar, acao, ident)
