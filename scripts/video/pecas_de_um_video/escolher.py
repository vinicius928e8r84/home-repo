import json
import re
from pathlib import Path

from scripts.video.montar.texto import fim_de_frase
from scripts.video.pecas_de_um_video.falado import ErroDePecas

REGRAS = json.loads(Path(__file__).with_name("regras.json").read_text(encoding="utf-8"))


def _limpa(palavra):
    return re.sub(r"^\W+|\W+$", "", palavra.lower().replace("’", "'"))


def _pergunta(frase):
    return frase["texto"].rstrip("\"”'").endswith("?")


def _frase(palavras, inteira, pausa_depois):
    return {
        "inicio": palavras[0]["inicio"], "fim": palavras[-1]["fim"], "texto": " ".join(p["palavra"] for p in palavras), "palavras": palavras,
        "inteira": inteira, "pausa_depois": pausa_depois,
    }


def _sem_muleta(palavras, inteira, pausa_depois, r):
    k = 0
    while k < len(palavras) and _limpa(palavras[k]["palavra"]) in r["muletas"] and palavras[k]["palavra"].endswith(","):
        k += 1
    if not k or len(palavras) - k < r["palavras_depois_da_muleta"]:
        return [_frase(palavras, inteira, pausa_depois)]
    primeira = palavras[k]["palavra"]
    resto = [{**palavras[k], "palavra": primeira[:1].upper() + primeira[1:]}, *palavras[k + 1:]]
    return [_frase(palavras[:k], True, resto[0]["inicio"] - palavras[k - 1]["fim"]), _frase(resto, inteira, pausa_depois)]


def frases(palavras, r=REGRAS):
    saida, atual = [], []
    for i, p in enumerate(palavras):
        atual.append(p)
        depois = palavras[i + 1] if i + 1 < len(palavras) else None
        if depois is None or fim_de_frase(p["palavra"]) or depois["inicio"] - p["fim"] > r["pausa_que_fecha_frase_s"]:
            saida += _sem_muleta(atual, fim_de_frase(p["palavra"]), depois["inicio"] - p["fim"] if depois else 9.0, r)
            atual = []
    return saida


def problemas(fs, i, j, idioma, r=REGRAS):
    achados, trecho = [], fs[i:j + 1]
    duracao = trecho[-1]["fim"] - trecho[0]["inicio"] + r["folga_antes_s"] + r["folga_depois_s"]
    if not r["duracao_minima_s"] <= duracao <= r["duracao_maxima_s"]:
        achados.append(f"tem {duracao:.1f} s; o corte precisa ter de {r['duracao_minima_s']} a {r['duracao_maxima_s']} s")
    if i and not fs[i - 1]["inteira"]:
        achados.append("começa no meio de uma frase")
    if not trecho[-1]["inteira"]:
        achados.append("acaba no meio de uma frase")
    if _pergunta(trecho[-1]):
        achados.append("acaba numa pergunta sem resposta")
    if not trecho[0]["texto"][0].isupper() and not trecho[0]["texto"][0].isdigit():
        achados.append("a primeira palavra não abre uma frase")
    primeira = _limpa(trecho[0]["palavras"][0]["palavra"])
    if primeira in r["depende_do_antes"].get(idioma, []):
        achados.append(f"abre com “{primeira}”, que depende do que veio antes")
    if any(f["pausa_depois"] > r["pausa_maxima_dentro_s"] for f in trecho[:-1]):
        achados.append(f"tem pausa de mais de {r['pausa_maxima_dentro_s']} s no meio")
    if sum(len(f["palavras"]) for f in trecho) / duracao < r["palavras_por_segundo_minimo"]:
        achados.append("tem fala de menos para o tempo")
    return achados


def gancho(frase, idioma, r=REGRAS):
    ditas = [_limpa(p["palavra"]) for p in frase["palavras"] if p["inicio"] - frase["inicio"] <= r["gancho"]["ate_s"]]
    sinais = {
        "pergunta": _pergunta(frase),
        "numero": any(re.search(r"\d", p) for p in ditas),
        "fala_com_voce": bool(set(ditas) & set(r["voce"].get(idioma, []))),
        "surpresa": bool(set(ditas) & set(r["surpresa"].get(idioma, []))),
        "historia": bool(ditas) and ditas[0] in r["historia"].get(idioma, []),
        "curta": 4 <= len(frase["palavras"]) <= r["gancho"]["palavras_maximo"],
    }
    return [nome for nome, tem in sinais.items() if tem]


def _candidato(fs, i, j, idioma, r):
    sinais = gancho(fs[i], idioma, r)
    duracao = fs[j]["fim"] - fs[i]["inicio"] + r["folga_antes_s"] + r["folga_depois_s"]
    nota = sum(r["gancho"]["pontos"][s] for s in sinais)
    motivos = list(sinais)
    if fs[j]["pausa_depois"] >= 0.6:
        nota += r["pontos_da_pausa_no_fim"]
        motivos.append("pausa_no_fim")
    if r["tamanho_bom_s"][0] <= duracao <= r["tamanho_bom_s"][1]:
        nota += r["pontos_do_tamanho_bom"]
        motivos.append("tamanho_bom")
    return {"inicio": round(fs[i]["inicio"], 2), "fim": round(fs[j]["fim"], 2), "nota": nota, "motivos": motivos, "abre": fs[i]["texto"], "fecha": fs[j]["texto"]}


def candidatos(fs, idioma, r=REGRAS):
    saida = []
    for i in range(len(fs)):
        for j in range(i, len(fs)):
            if fs[j]["fim"] - fs[i]["inicio"] > r["duracao_maxima_s"]:
                break
            if not problemas(fs, i, j, idioma, r):
                saida.append(_candidato(fs, i, j, idioma, r))
    return sorted(saida, key=lambda c: (-c["nota"], c["inicio"], c["fim"]))


def _separados(lista, usados, quantos):
    postos = []
    for c in lista:
        if len(postos) == quantos:
            break
        if all(c["fim"] <= u["inicio"] or c["inicio"] >= u["fim"] for u in usados + postos):
            postos.append(c)
    return postos


def escolher(fs, idioma, quantos, r=REGRAS):
    if not r["cortes_minimo"] <= quantos <= r["cortes_maximo"]:
        raise ErroDePecas(f"peça de {r['cortes_minimo']} a {r['cortes_maximo']} cortes")
    lista = candidatos(fs, idioma, r)
    postos = _separados(lista, [], quantos)
    if len(postos) < r["cortes_minimo"]:
        raise ErroDePecas(f"só {len(postos)} trechos passam nas regras; confira a pontuação da transcrição ou use um vídeo mais longo")
    aberturas = {c["inicio"] for c in postos}
    reservas = []
    for c in lista:
        if c["inicio"] not in aberturas and len(reservas) < r["reservas"]:
            aberturas.add(c["inicio"])
            reservas.append(c)
    return sorted(postos, key=lambda c: c["inicio"]), reservas


def encaixar(fs, corte, idioma, r=REGRAS):
    i = min(range(len(fs)), key=lambda k: abs(fs[k]["inicio"] - corte["inicio"]))
    j = min(range(len(fs)), key=lambda k: abs(fs[k]["fim"] - corte["fim"]))
    achados = []
    if abs(fs[i]["inicio"] - corte["inicio"]) > r["encaixe_s"]:
        achados.append(f"nenhuma frase começa em {corte['inicio']} s; a mais perto começa em {fs[i]['inicio']:.2f} s")
    if abs(fs[j]["fim"] - corte["fim"]) > r["encaixe_s"]:
        achados.append(f"nenhuma frase acaba em {corte['fim']} s; a mais perto acaba em {fs[j]['fim']:.2f} s")
    if j < i:
        achados.append("o fim vem antes do início")
    return i, j, achados or problemas(fs, i, j, idioma, r)


def janela(fs, i, j, r=REGRAS):
    antes = fs[i - 1]["fim"] if i else 0.0
    depois = fs[j]["fim"] + fs[j]["pausa_depois"]
    return max(antes, fs[i]["inicio"] - r["folga_antes_s"], 0.0), min(depois, fs[j]["fim"] + r["folga_depois_s"])
