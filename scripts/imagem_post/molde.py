import base64
import html
from pathlib import Path

PASTA = Path(__file__).parent
TRACO = '<svg viewBox="0 0 48 48"><path d="M9 25 C13 29 17 34 20 39 C25 26 33 14 44 6" pathLength=1 /></svg>'


def _e(valor):
    return html.escape(str(valor))


def _linha(nome, trilho, destaque):
    classe = "linha sim" if destaque else "linha"
    return f'<div class="{classe}"><div class=nome>{_e(nome)}</div><div class=trilho>{trilho}</div></div>'


def barras(dados):
    linhas = []
    for nome, valor, *destaque in dados["linhas"]:
        numero = f"<span class=n>{_e(valor)}</span>"
        cheio = f'<div class=cheio style="width:{100 * valor / dados["total"]}%">{numero}</div>'
        linhas.append(_linha(nome, cheio if valor else numero, destaque))
    return "".join(linhas)


def lista(dados):
    cheio, vazio = f"<div class=cheio>{_e(dados['sim'])}</div>", f"<span class=vazio>{_e(dados['nao'])}</span>"
    return "".join(_linha(i, cheio if sim else vazio, sim) for i, sim in enumerate(dados["linhas"], 1))


def numero(dados):
    partes = "".join(
        f'<div class="{"sim" if destaque else ""}" style="flex:{peso} 0 0">{_e(nome)}</div>'
        for nome, peso, *destaque in dados["partes"]
    )
    nome, valor = dados["resto"]
    return (
        f"<div class=gigante>{_e(dados['numero'])}<small>{_e(dados['de'])}</small></div><div class=partes>{partes}</div>"
        f"<div class=resto><span>{_e(nome)}</span><span class=n>{_e(valor)}</span></div>"
    )


def _cedula(dados, indice, voto):
    nome = f"{dados['item']} {indice}" if voto else f"{indice} {dados['nulo']}"
    opcoes = "".join(
        f'<p class="{"escolha" if n == voto else ""}"><span class=caixa>{TRACO if n == voto else ""}</span>{_e(opcao)}</p>'
        for n, opcao in enumerate(dados["opcoes"], 1)
    )
    return f'<div class=vaga><div class="cedula {"voto" if voto else "nula"}"><p>{_e(nome)}</p>{opcoes}</div></div>'


def cedulas(dados):
    votos = dados["votos"]
    ganhou = max(votos.count(n) for n in range(1, len(dados["opcoes"]) + 1))
    placar = "<br>".join(_e(linha) for linha in dados["placar"])
    papeis = "".join(_cedula(dados, i, voto) for i, voto in enumerate(votos, 1))
    return f"{papeis}<div class=placar><b>{ganhou}</b><span>{placar}</span></div>"


TIPOS = {"barras": barras, "lista": lista, "numero": numero, "cedulas": cedulas}


def _estilo():
    fonte = base64.b64encode((PASTA / "inter-latin-wght-normal.woff2").read_bytes()).decode()
    return (PASTA / "molde.css").read_text(encoding="utf-8").replace("FONTE", f"data:font/woff2;base64,{fonte}")


def pagina(dados):
    primeira, *resto = dados["titulo"]
    titulo = _e(primeira) + "".join(f"<b>{_e(linha)}</b>" for linha in resto)
    pe = dados["rodape"]
    rodape = f"{pe['fonte']}, {pe['data']}. {pe['ressalva']}"
    return (
        f'<!doctype html><meta charset=utf-8><style>{_estilo()}</style><body class="{"" if resto else "calmo"}">'
        f'<h1>{titulo}</h1><p class=medida>{_e(dados["medida"])}</p>'
        f'<div class="corpo {dados["tipo"]}">{TIPOS[dados["tipo"]](dados)}</div><p class=rodape>{_e(rodape)}</p>'
    )
