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


def _sem_muleta(palavras, inteira, pausa_depois):
    k = 0
    while k < len(palavras) and _limpa(palavras[k]["palavra"]) in REGRAS["muletas"] and palavras[k]["palavra"].endswith(","):
        k += 1
    if not k or len(palavras) - k < REGRAS["palavras_depois_da_muleta"]:
        return [_frase(palavras, inteira, pausa_depois)]
    primeira = palavras[k]["palavra"]
    resto = [{**palavras[k], "palavra": primeira[:1].upper() + primeira[1:]}, *palavras[k + 1:]]
    return [_frase(palavras[:k], True, resto[0]["inicio"] - palavras[k - 1]["fim"]), _frase(resto, inteira, pausa_depois)]


def frases(palavras):
    saida, atual = [], []
    for i, p in enumerate(palavras):
        atual.append(p)
        depois = palavras[i + 1] if i + 1 < len(palavras) else None
        if depois is None or fim_de_frase(p["palavra"]) or depois["inicio"] - p["fim"] > REGRAS["pausa_que_fecha_frase_s"]:
            saida += _sem_muleta(atual, fim_de_frase(p["palavra"]), depois["inicio"] - p["fim"] if depois else 9.0)
            atual = []
    return saida


def _abertura(frase, idioma):
    primeira = _limpa(frase["palavras"][0]["palavra"])
    achados = []
    if not frase["texto"][0].isupper() and not frase["texto"][0].isdigit():
        achados.append("a primeira palavra não abre uma frase")
    if primeira in REGRAS["depende_do_antes"].get(idioma, []):
        achados.append(f"abre com “{primeira}”, que depende do que veio antes")
    return achados


def _fecho(frase):
    if not frase["inteira"]:
        return ["acaba no meio de uma frase"]
    return ["acaba numa pergunta sem resposta"] if _pergunta(frase) else []


def _ritmo(trecho, duracao):
    achados = []
    if not REGRAS["duracao_minima_s"] <= duracao <= REGRAS["duracao_maxima_s"]:
        achados.append(f"tem {duracao:.1f} s; o corte precisa ter de {REGRAS['duracao_minima_s']} a {REGRAS['duracao_maxima_s']} s")
    if any(f["pausa_depois"] > REGRAS["pausa_maxima_dentro_s"] for f in trecho[:-1]):
        achados.append(f"tem pausa de mais de {REGRAS['pausa_maxima_dentro_s']} s no meio")
    if sum(len(f["palavras"]) for f in trecho) / duracao < REGRAS["palavras_por_segundo_minimo"]:
        achados.append("tem fala de menos para o tempo")
    return achados


def problemas(fs, i, j, idioma):
    trecho = fs[i:j + 1]
    duracao = trecho[-1]["fim"] - trecho[0]["inicio"] + REGRAS["folga_antes_s"] + REGRAS["folga_depois_s"]
    achados = ["começa no meio de uma frase"] if i and not fs[i - 1]["inteira"] else []
    return achados + _abertura(trecho[0], idioma) + _fecho(trecho[-1]) + _ritmo(trecho, duracao)


def gancho(frase, idioma):
    ditas = [_limpa(p["palavra"]) for p in frase["palavras"] if p["inicio"] - frase["inicio"] <= REGRAS["gancho"]["ate_s"]]
    sinais = {
        "pergunta": _pergunta(frase),
        "numero": any(re.search(r"\d", p) for p in ditas),
        "fala_com_voce": bool(set(ditas) & set(REGRAS["voce"].get(idioma, []))),
        "surpresa": bool(set(ditas) & set(REGRAS["surpresa"].get(idioma, []))),
        "historia": bool(ditas) and ditas[0] in REGRAS["historia"].get(idioma, []),
        "curta": 4 <= len(frase["palavras"]) <= REGRAS["gancho"]["palavras_maximo"],
    }
    return [nome for nome, tem in sinais.items() if tem]


def _candidato(fs, i, j, idioma):
    sinais = gancho(fs[i], idioma)
    duracao = fs[j]["fim"] - fs[i]["inicio"] + REGRAS["folga_antes_s"] + REGRAS["folga_depois_s"]
    nota = sum(REGRAS["gancho"]["pontos"][s] for s in sinais)
    motivos = list(sinais)
    if fs[j]["pausa_depois"] >= 0.6:
        nota += REGRAS["pontos_da_pausa_no_fim"]
        motivos.append("pausa_no_fim")
    if REGRAS["tamanho_bom_s"][0] <= duracao <= REGRAS["tamanho_bom_s"][1]:
        nota += REGRAS["pontos_do_tamanho_bom"]
        motivos.append("tamanho_bom")
    return {"inicio": round(fs[i]["inicio"], 2), "fim": round(fs[j]["fim"], 2), "nota": nota, "motivos": motivos, "abre": fs[i]["texto"], "fecha": fs[j]["texto"]}


def candidatos(fs, idioma):
    saida = []
    for i in range(len(fs)):
        for j in range(i, len(fs)):
            if fs[j]["fim"] - fs[i]["inicio"] > REGRAS["duracao_maxima_s"]:
                break
            if not problemas(fs, i, j, idioma):
                saida.append(_candidato(fs, i, j, idioma))
    return sorted(saida, key=lambda c: (-c["nota"], c["inicio"], c["fim"]))


def _separados(lista, usados, quantos):
    postos = []
    for c in lista:
        if len(postos) == quantos:
            break
        if all(c["fim"] <= u["inicio"] or c["inicio"] >= u["fim"] for u in usados + postos):
            postos.append(c)
    return postos


def escolher(fs, idioma, quantos):
    if not REGRAS["cortes_minimo"] <= quantos <= REGRAS["cortes_maximo"]:
        raise ErroDePecas(f"peça de {REGRAS['cortes_minimo']} a {REGRAS['cortes_maximo']} cortes")
    lista = candidatos(fs, idioma)
    postos = _separados(lista, [], quantos)
    if len(postos) < REGRAS["cortes_minimo"]:
        raise ErroDePecas(f"só {len(postos)} trechos passam nas regras; confira a pontuação da transcrição ou use um vídeo mais longo")
    aberturas = {c["inicio"] for c in postos}
    reservas = []
    for c in lista:
        if c["inicio"] not in aberturas and len(reservas) < REGRAS["reservas"]:
            aberturas.add(c["inicio"])
            reservas.append(c)
    return sorted(postos, key=lambda c: c["inicio"]), reservas


def encaixar(fs, corte, idioma):
    i = min(range(len(fs)), key=lambda k: abs(fs[k]["inicio"] - corte["inicio"]))
    j = min(range(len(fs)), key=lambda k: abs(fs[k]["fim"] - corte["fim"]))
    achados = []
    if abs(fs[i]["inicio"] - corte["inicio"]) > REGRAS["encaixe_s"]:
        achados.append(f"nenhuma frase começa em {corte['inicio']} s; a mais perto começa em {fs[i]['inicio']:.2f} s")
    if abs(fs[j]["fim"] - corte["fim"]) > REGRAS["encaixe_s"]:
        achados.append(f"nenhuma frase acaba em {corte['fim']} s; a mais perto acaba em {fs[j]['fim']:.2f} s")
    if j < i:
        achados.append("o fim vem antes do início")
    return i, j, achados or problemas(fs, i, j, idioma)


def janela(fs, i, j):
    antes = fs[i - 1]["fim"] if i else 0.0
    depois = fs[j]["fim"] + fs[j]["pausa_depois"]
    return max(antes, fs[i]["inicio"] - REGRAS["folga_antes_s"], 0.0), min(depois, fs[j]["fim"] + REGRAS["folga_depois_s"])
