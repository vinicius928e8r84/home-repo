import json
import re
import sys
import time
from pathlib import Path

NOME_FONTE = "15 uma fonte por cena: cena com mapa do Astra não tem motion nem cobertura do tldraw por cima"
NOME_AVISO = "16 o aviso do tldraw só fica em cena com tldraw"
ESTILO = Path(__file__).resolve().parents[1] / "mapa" / "estilo.json"
FONTE_DO_ASTRA = "astra"
NOME_COBERTURA = "17 todo trecho de cena do Astra está em tela de mapa ou inteiro sob uma cobertura (a tela gravada não aparece crua)"
CRU_MIN_S = 0.1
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


def imagem_do_astra_da_cena(cobertura, cena):
    if cobertura.get("do_mapa"):
        return True
    if not cena.get("mapa"):
        return False
    pasta = Path(str(cena["mapa"]["arquivo"])).parent
    return pasta in Path(str(cobertura["imagem"])).parents


def coberturas_sobre_o_astra(cfg, astra):
    return [f"cena {c['cena']} ({astra[int(c['cena'])]['nome']}): a cobertura “{c['de']}” põe {c['imagem']}, do tldraw, por cima do mapa do Astra" for c in cfg.get("coberturas", []) if c.get("imagem") and int(c["cena"]) in astra and not imagem_do_astra_da_cena(c, astra[int(c["cena"])])]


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


def palavras(texto):
    return re.findall(r"\w+", str(texto).casefold())


def trechos_da_lista(cfg, raiz):
    bruto = cfg.get("trechos")
    if bruto is None:
        lido = json.loads((Path(raiz) / cfg["takes"]).read_text(encoding="utf-8"))
        bruto = lido["trechos"] if isinstance(lido, dict) else lido
    usados = [dict(t) for t in bruto if t.get("usar", True)]
    origem = [t.get("tela") or tela_de(cfg, t) for t in usados]
    for aj in cfg.get("ajustes", []):
        usados[int(aj["trecho"]) - 1].update(aj["muda"])
    return [{"i": i, "cena": int(t["cena"]), "inicio": float(t["inicio"]), "fim": float(t["fim"]), "texto": t.get("texto") or t.get("frase") or "", "tela": t.get("tela") or tela_de(cfg, t), "origem": origem[i]} for i, t in enumerate(usados)]


def tela_de(cfg, t):
    nome, meio = Path(t["arquivo"]).name, (float(t["inicio"]) + float(t["fim"])) / 2
    achada = next((r["tela"] for r in cfg.get("tela_de", []) if r.get("arquivo", "") in nome and r.get("de", -1e9) <= meio < r.get("ate", 1e9)), None)
    return achada or cfg.get("tela_padrao", "camera")


def e_de_rosto(cfg, nome):
    return nome == "camera" or (cfg.get("telas") or {}).get(nome, {}).get("conta_como") == "camera"


def e_de_mapa(cfg, nome):
    return (cfg.get("telas") or {}).get(nome, {}).get("zoom") == "dono"


def mostra_a_gravacao(cfg, t):
    if e_de_rosto(cfg, t["tela"]):
        return False
    if not e_de_mapa(cfg, t["tela"]):
        return True
    origem = t.get("origem", t["tela"])
    return not e_de_mapa(cfg, origem) and not e_de_rosto(cfg, origem)


def onde_se_diz(da_cena, frase, vez=1):
    alvo = palavras(frase)
    for k, t in enumerate(da_cena):
        texto = palavras(t["texto"])
        for j in range(len(texto) - len(alvo) + 1):
            vez -= alvo != [] and texto[j:j + len(alvo)] == alvo
            if vez == 0:
                return k, j, j + len(alvo) == len(texto)
    return None


def tapados_por_uma_cobertura(c, da_cena):
    de = onde_se_diz(da_cena, c["de"], c.get("vez", 1))
    if de is None:
        return set()
    ini = de[0] if de[1] == 0 else de[0] + 1
    fim = len(da_cena) - 1
    if c.get("ate_trecho") is not None:
        fim = next((k for k, t in enumerate(da_cena) if t["i"] + 1 == int(c["ate_trecho"])), de[0])
    elif c.get("ate"):
        ate = onde_se_diz(da_cena, c["ate"], c.get("vez_ate", 1))
        fim = de[0] if ate is None else ate[0] if ate[2] else ate[0] - 1
    return {t["i"] for t in da_cena[ini:fim + 1]}


def tapados_por_cobertura(cfg, da_cena, cena):
    tapados = set()
    for c in cfg.get("coberturas", []):
        if int(c["cena"]) == cena and (c.get("imagem") or c.get("do_mapa")):
            tapados |= tapados_por_uma_cobertura(c, da_cena)
    return tapados


def hora(s):
    return f"{int(s // 60)}:{s % 60:05.2f}"


def achados_de_cobertura_do_mapa(cfg, trechos):
    achados = []
    for cena in sorted(cenas_do_astra(cfg)):
        da_cena = [t for t in trechos if t["cena"] == cena]
        tapados = tapados_por_cobertura(cfg, da_cena, cena)
        for t in (t for t in da_cena if mostra_a_gravacao(cfg, t)):
            if t["i"] not in tapados and t["fim"] - t["inicio"] > CRU_MIN_S + 1e-9:
                achados.append(f"cena {cena}: de {hora(t['inicio'])} a {hora(t['fim'])} a tela gravada (terminal/navegador) aparece crua (trecho {t['i'] + 1}, tempo da gravação; a gravação não é de mapa e nenhuma cobertura o cobre por inteiro)")
    return achados


def conferir_uma_fonte(c):
    cfg = c.parte.cfg
    c.rel.trava("estilo", NOME_FONTE, achados_de_uma_fonte(cfg), "nenhuma cena de mapa do Astra tem motion ou cobertura do tldraw por cima")
    c.rel.trava("estilo", NOME_AVISO, achados_do_aviso(cfg), "o aviso do tldraw está coberto onde não há tldraw")
    c.rel.trava("estilo", NOME_COBERTURA, achados_de_cobertura_do_mapa(cfg, trechos_da_lista(cfg, c.parte.raiz)), "todo trecho de cena do Astra tem mapa ou cobertura")


def main(caminho):
    t0 = time.perf_counter()
    cfg = json.loads(Path(caminho).read_text(encoding="utf-8"))
    achados = {NOME_FONTE: achados_de_uma_fonte(cfg), NOME_AVISO: achados_do_aviso(cfg), NOME_COBERTURA: achados_de_cobertura_do_mapa(cfg, trechos_da_lista(cfg, Path(caminho).resolve().parents[1]))}
    for nome, lista in achados.items():
        print(f"{nome}: {len(lista)} problema(s)", *lista, sep="\n  ")
    print(f"checagem: {(time.perf_counter() - t0) * 1000:.1f} ms")
    return int(any(achados.values()))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else print(USO) or 2)
