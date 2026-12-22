import json
import math
from functools import lru_cache
from pathlib import Path

from scripts.video.montar.base import dizer
from scripts.video.montar.legenda_largura import _medir

ESTILO_DO_MAPA = Path(__file__).resolve().parents[1] / "mapa" / "estilo.json"
CENAS_DO_MAPA = Path(__file__).resolve().parents[1] / "mapa" / "cenas"
NA_TELA_DESDE_O_COMECO = ("@inicio", "@fixo")


@lru_cache(maxsize=None)
def _cores():
    return json.loads(ESTILO_DO_MAPA.read_text(encoding="utf-8"))["cores"]


def cor_ass(nome):
    r, g, b = _cores()[nome]
    return f"&H00{b:02X}{g:02X}{r:02X}&"


def risco(largura, semente, passo=12):
    pontos = [(x, round(3 * math.sin(x / 37 + semente), 1)) for x in range(0, int(largura) + 1, passo)]
    return "m " + " l ".join(f"{x} {y}" for x, y in pontos)


def faixa(largura, espessura, semente, passo=24):
    xs = list(range(0, int(largura) + 1, passo)) + [int(largura)]
    cima = [(x, round(1.5 * math.sin(x / 37 + semente), 1)) for x in xs]
    return "m " + " l ".join(f"{x} {y}" for x, y in cima + [(x, y + espessura) for x, y in reversed(cima)])


def ass_t(t):
    cs = max(0, int(round(t * 100)))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def eventos(P, janela, texto, lugar):
    et, (numero, titulo) = P.pd.etiqueta, texto
    wn = _medir(numero, et.arquivo_da_fonte, et.numero_tamanho)
    wt = _medir(titulo, et.arquivo_da_fonte, et.titulo_tamanho)
    x0, y0 = lugar
    sub = round(x0 + wn + et.vao)
    fade = f"\\fad({et.fade_entra},{et.fade_sai})"
    fonte = f"\\fn{et.fonte}"
    d = f"{ass_t(janela[0])},{ass_t(janela[1])}"
    clip0 = f"\\clip({sub - 4},{y0 + 80},{sub - 4},{y0 + 120})"
    clip1 = f"\\clip({sub - 4},{y0 + 80},{int(sub + wt + 20)},{y0 + 120})"
    revela = f"{clip0}\\t({et.risco_entra},{et.risco_entra + et.risco_dura},{clip1})"
    return [
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an1\\pos({x0},{y0 + 96}){fade}{fonte}\\fs{et.numero_tamanho}\\bord0\\shad0\\1c{cor_ass(et.cor_numero)}}}{numero}",
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an1\\pos({sub},{y0 + 84}){fade}{fonte}\\fs{et.titulo_tamanho}\\bord0\\shad0\\1c{cor_ass(et.cor_titulo)}}}{titulo}",
        f"Dialogue: 1,{d},Rodape,,0,0,0,,{{\\an7\\pos({sub},{y0 + 98}){fade}{revela}\\bord{et.traco}\\shad0\\1a&HFF&\\3c{cor_ass(et.cor_numero)}\\p1}}{risco(wt + 10, 1.1)}",
    ]


def assinatura(P, janela, texto):
    et = P.pd.etiqueta
    a = et.assinatura
    linha = f"{texto[0]} / {texto[1]}"
    larg = round(_medir(linha, et.arquivo_da_fonte, a.tamanho))
    d = f"{ass_t(janela[0])},{ass_t(janela[1])}"
    fade = f"\\fad({et.fade_entra},{et.fade_sai})"
    return [
        f"Dialogue: 2,{d},Rodape,,0,0,0,,{{\\an7\\pos({a.x},{a.y}){fade}\\fn{et.fonte}\\fs{a.tamanho}\\bord0\\shad0\\1c{a.cor}}}{linha}",
        f"Dialogue: 1,{d},Rodape,,0,0,0,,{{\\an7\\pos({a.x - 3},{a.y + a.distancia}){fade}\\bord0\\shad0\\1c{a.cor_traco}\\p1}}{faixa(max(larg + 6, a.traco_minimo), a.traco, 1.1)}",
    ]


def lugar_do(P, c, texto):
    from scripts.video.montar.rodape_lugar import lugar
    et = P.pd.etiqueta
    larg = _medir(texto[0], et.arquivo_da_fonte, et.numero_tamanho) + et.vao + _medir(texto[1], et.arquivo_da_fonte, et.titulo_tamanho)
    return lugar(P, c, (int(larg), et.numero_tamanho + 20))


def _igual(a, b):
    return " ".join(a.casefold().split()) == " ".join(b.casefold().split())


def titulo_do_mapa_na_tela(P, c, nome):
    arquivo = (P.cenas[c].get("mapa") or {}).get("arquivo")
    fonte = CENAS_DO_MAPA / f"{Path(arquivo).stem}.json" if arquivo else None
    if fonte is None or not fonte.exists():
        return False
    passos = json.loads(fonte.read_text(encoding="utf-8")).get("passos", [])
    return any(p.get("tipo") == "titulo" and _igual(p.get("texto") or "", nome)
               for s in passos if s.get("na") in NA_TELA_DESDE_O_COMECO for p in s.get("pecas", []))


def etiquetas(P, ini_das_cenas, saida):
    et = P.pd.etiqueta
    base = int(P.cfg.get("etiqueta_base", 0))
    cenas = sorted(ini_das_cenas)
    ev = []
    for n, c in enumerate(cenas):
        if (n == 0 and P.cfg.get("primeira_sem_etiqueta", False)) or P.cenas[c].get("sem_etiqueta"):
            continue
        if et.modo == "caixa" and titulo_do_mapa_na_tela(P, c, P.cenas[c]["nome"]):
            dizer(f"rodape de capitulo: cena {c} sem rodape, o titulo do mapa na tela ja diz \"{P.cenas[c]['nome']}\"")
            continue
        t = saida(P, ini_das_cenas[c])
        texto = (f"{base + c:02d}", P.cenas[c]["nome"].capitalize())
        if et.modo == "helium":
            from scripts.video.montar import helium
            ev += helium.eventos(P, (t + et.helium.entra_depois, t + et.helium.sai_depois), texto)
            continue
        if et.modo == "rota":
            from scripts.video.montar import rota
            ev += rota.eventos(P, t, texto, (n, len(cenas)))
            continue
        janela = (t + et.entra_depois, t + et.sai_depois)
        ev += assinatura(P, janela, texto) if et.modo == "assinatura" else eventos(P, janela, texto, lugar_do(P, c, texto))
    dizer(f"rodape de capitulo: {len(ev)} eventos, modo {et.modo}")
    return ev
