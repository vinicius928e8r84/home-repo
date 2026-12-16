from scripts.video.conferir import imagem as img
from scripts.video.conferir.base import LIMITES, mmss
from scripts.video.conferir.cortes import pecas_no_video
from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.plano import palavras_no_corte
from scripts.video.montar.revelacao import revelacoes
from scripts.video.montar.telas import regra_telas
from scripts.video.montar.tempo import deixa


def esperado_no_video(P):
    saida = []
    for s in pecas_no_video(P):
        conta = P.telas[s["tela"]].get("conta_como", s["tela"])
        if not saida or saida[-1][2] != conta:
            saida.append([s["v0"], s["v1"], conta])
        else:
            saida[-1][1] = s["v1"]
    return saida


def trocas_fora_do_plano(vistas, esperado, folga):
    previstas = [e[0] for e in esperado[1:]]
    return [(t, n) for t, n in vistas[1:] if not any(abs(t - p) <= folga for p in previstas)]


def conferir_telas(c, im):
    P, lim = c.parte, LIMITES["imagem"]
    esperado = esperado_no_video(P)
    taxa = im["taxa"]
    estavel = []
    for i, n in enumerate(im["classes"]):
        t = i / taxa
        if not estavel or (estavel[-1][1] != n and all(m == n for m in im["classes"][i:i + int(lim["corrida_minima_s"] * taxa)])):
            estavel.append((t, n))
    erradas = trocas_fora_do_plano(estavel, esperado, lim["folga_troca_s"])
    achados = [f"a imagem troca para “{n}” em {mmss(t)} e o roteiro não pede troca aí" for t, n in erradas]
    faltam = [f"o roteiro pede “{n}” em {mmss(a)} e a imagem não troca" for a, _, n in esperado[1:] if not any(abs(t - a) <= lim["folga_troca_s"] for t, _ in estavel[1:])]
    viol, _ = regra_telas(P)
    c.rel.trava("regras", "1 a tela só troca onde o roteiro pede", achados + faltam + viol, f"{len(esperado)} trechos de tela no vídeo, todas as trocas onde o roteiro pede")


def primeira_tela_real(c, im):
    if c.parte is not None:
        primeira = next((e[0] for e in esperado_no_video(c.parte) if e[2] != "camera"), None)
    else:
        primeira = next((i / im["taxa"] for i, n in enumerate(im["classes"]) if n != "camera"), None)
    return f"a primeira aparece em {mmss(primeira)}" if primeira is not None else "nenhuma aparece"


def reais_antes_dos_10s(c, im):
    ate = LIMITES["imagem"]["tela_real_ate_s"]
    vistas = [i / im["taxa"] for i, n in enumerate(im["classes"]) if n != "camera" and i / im["taxa"] < ate]
    if vistas:
        return []
    quando = primeira_tela_real(c, im)
    return [f"o vídeo abre com a câmera: tela real (mapa, terminal) antes de {ate:.0f} s não há; {quando}"]


def codigo_sem_zoom(P):
    return [f"{mmss(s['v0'])}: tela “{s['tela']}” de código sem zoom" for s in pecas_no_video(P) if P.telas[s["tela"]].get("conta_como", s["tela"]) == "terminal" and s["zoom"] <= 1.0]


def rostos(P):
    lim, saida, atual = LIMITES["imagem"], [], None
    for s in pecas_no_video(P):
        tipo = "rosto" if s["tela"] == "camera" and s["zoom"] >= 1.25 else "cheia" if P.telas[s["tela"]].get("zoom") == "nenhum" else None
        if tipo and atual and atual[0] == tipo:
            atual[2] = s["v1"]
        elif tipo:
            atual = [tipo, s["v0"], s["v1"]]
            saida.append(atual)
        else:
            atual = None
    return [r for r in saida if r[2] - r[1] >= lim["rosto_minimo_s"]]


def rostos_vistos(im):
    lim, saida, inicio = LIMITES["imagem"], [], None
    for i, n in enumerate(im["classes"] + [None]):
        if n == "camera" and inicio is None:
            inicio = i
        elif n != "camera" and inicio is not None:
            if (i - inicio) / im["taxa"] >= lim["rosto_minimo_s"]:
                saida.append(["rosto", inicio / im["taxa"], i / im["taxa"]])
            inicio = None
    return saida


def conferir_estilo_de_imagem(c, im):
    P, lim = c.parte, LIMITES["imagem"]
    esp = rostos(P) if P is not None else rostos_vistos(im)
    c.rel.trava("estilo", "3 pelo menos 3 trechos de rosto aproximado ou tela cheia", [] if len(esp) >= lim["rostos_minimos"] else [f"só {len(esp)} trecho(s), pedido {lim['rostos_minimos']}"],
                f"{len(esp)} trechos: " + ", ".join(f"{k} em {mmss(a)}" for k, a, _ in esp))
    c.rel.trava("estilo", "4 tela real antes dos 10 s", reais_antes_dos_10s(c, im), "há tela real nos primeiros 10 s")
    if P is not None:
        c.rel.trava("estilo", "4 todo trecho de código com zoom", codigo_sem_zoom(P), "nenhum trecho de código sem zoom")
    a, b = img.maior_parado(im)
    c.rel.trava("estilo", "2 imagem inteira muda dentro do limiar de tela do dono", [f"imagem sem mudança por {b - a:.1f} s a partir de {mmss(a)}"] if b - a > lim["maior_sem_mudanca_s"] else [],
                f"o maior trecho sem mudança mede {b - a:.1f} s, em {mmss(a)}")
    c.rel.sem_medida("estilo", "2 tela parada, fora da faixa da legenda e o mapa sem peça nova", "a construir (#211): trava `tela-parada`; a medida de quadro inteiro acima conta a troca da legenda como mudança")
    preto, congelado = img.quadros_ruins(im)
    ruins = [f"quadro preto por {b - a:.1f} s em {mmss(a)}" for a, b in preto] + [f"câmera congelada por {b - a:.1f} s em {mmss(a)}" for a, b in congelado]
    c.rel.trava("regras", "sem quadro preto nem parado", ruins, "nenhum quadro preto nem imagem de câmera congelada")


def conferir_revelacao(c):
    P, lim = c.parte, LIMITES["revelacao"]
    pal, vel = palavras_no_corte(P), P.pd.ritmo.velocidade
    achados, total = [], 0
    try:
        rev = revelacoes(P)
    except ErroDeMontagem as erro:
        c.rel.trava("estilo", "1 cada peça do mapa entra na palavra dela", [str(erro)], "")
        return
    for cena, r in rev.items():
        cfg = P.cenas[cena]["revelar"]["elementos"]
        for e, el in zip(cfg, r["els"]):
            if e["na"] == "@inicio":
                continue
            total += 1
            palavra = deixa(pal, cena, e["na"], e.get("vez", 1))
            if palavra is not None and (palavra - el["t"]) / vel > lim["adianto_maximo_s"]:
                achados.append(f"cena {cena}: a peça “{e['caixa']}” entra {(palavra - el['t']) / vel:.2f} s antes de “{e['na']}”")
    c.rel.trava("estilo", "1 cada peça do mapa entra na palavra dela", achados, f"{total} peças ligadas a uma palavra, nenhuma entra mais de {lim['adianto_maximo_s']} s antes")
