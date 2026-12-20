import json
import sys
import time
from pathlib import Path

NOME_FONTE = "15 uma fonte por cena: cena com mapa do Astra não tem motion nem cobertura do tldraw por cima"
NOME_AVISO = "16 o aviso do tldraw só fica em cena com tldraw"
ESTILO = Path(__file__).resolve().parents[1] / "mapa" / "estilo.json"
FONTE_DO_ASTRA = "astra"
USO = "python -m scripts.video.conferir.uma_fonte PARTE.json"


def cena_do_astra(cena):
    return bool(cena.get("camada")) or FONTE_DO_ASTRA in str((cena.get("mapa") or {}).get("arquivo", "")).lower()


def cenas_do_astra(cfg):
    return {int(n): c for n, c in cfg["cenas"].items() if cena_do_astra(c)}


def desenha_no_mapa(motion):
    tipos = sorted({e.get("tipo", "?") for e in motion.get("elementos", []) if e.get("tipo") != "video"})
    return (["imagem do mapa antigo"] if motion.get("imagem") else []) + tipos


def ponta(p):
    return p.get("trecho", p.get("na", "?")) if isinstance(p, dict) else p


def motions_sobre_o_astra(cfg, astra):
    achados = []
    for m in cfg.get("motions", []):
        tipos = desenha_no_mapa(m)
        if int(m["cena"]) in astra and tipos:
            achados.append(f"cena {m['cena']} ({astra[int(m['cena'])]['nome']}): o motion “{m['nome']}” desenha {', '.join(tipos)} do tldraw por cima do mapa do Astra (de {ponta(m.get('de'))} a {ponta(m.get('ate'))})")
    return achados


def coberturas_sobre_o_astra(cfg, astra):
    return [f"cena {c['cena']} ({astra[int(c['cena'])]['nome']}): a cobertura “{c['de']}” põe {c['imagem']}, do tldraw, por cima do mapa do Astra" for c in cfg.get("coberturas", []) if int(c["cena"]) in astra]


def achados_de_uma_fonte(cfg):
    astra = cenas_do_astra(cfg)
    return motions_sobre_o_astra(cfg, astra) + coberturas_sobre_o_astra(cfg, astra)


def cobre(caixa, alvo):
    return caixa[0] <= alvo[0] and caixa[1] <= alvo[1] and caixa[2] >= alvo[2] and caixa[3] >= alvo[3]


def aviso_do_tldraw():
    return json.loads(ESTILO.read_text(encoding="utf-8"))["marca_dagua_do_tldraw"]


def achados_do_aviso(cfg, alvo=None):
    alvo = alvo or aviso_do_tldraw()
    astra = cenas_do_astra(cfg)
    caixas = [c for lista in (cfg.get("pintar") or {}).values() for c in lista]
    if not astra or any(cobre(c, alvo) for c in caixas):
        return []
    return [f"as cenas {', '.join(map(str, sorted(astra)))} são do Astra, sem tldraw, mas nenhuma caixa de pintar cobre o aviso “Made with tldraw” do recorte da câmera (caixa {alvo}); pinte com a cor do fundo"]


def conferir_uma_fonte(c):
    cfg = c.parte.cfg
    c.rel.trava("estilo", NOME_FONTE, achados_de_uma_fonte(cfg), "nenhuma cena de mapa do Astra tem motion ou cobertura do tldraw por cima")
    c.rel.trava("estilo", NOME_AVISO, achados_do_aviso(cfg), "o aviso do tldraw está coberto onde não há tldraw")


def main(caminho):
    t0 = time.perf_counter()
    cfg = json.loads(Path(caminho).read_text(encoding="utf-8"))
    achados = {NOME_FONTE: achados_de_uma_fonte(cfg), NOME_AVISO: achados_do_aviso(cfg)}
    for nome, lista in achados.items():
        print(f"{nome}: {len(lista)} problema(s)", *lista, sep="\n  ")
    print(f"checagem: {(time.perf_counter() - t0) * 1000:.1f} ms")
    return int(any(achados.values()))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else print(USO) or 2)
