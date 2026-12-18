import argparse
import json
import os
import sys
from collections import Counter

from scripts.freios import saida_utf8
from scripts.video import acustica, audio, fatias_corte, voz
from scripts.video.voz_texto import Achado

REGRA = "treino-com-fatias"
TRIO = 3
JEITOS = ("neutra", "enfatica", "emotiva")
TOLERANCIA_S = 0.02
USO = """Gera e confere as fatias 1 a 6 do áudio modelo de cada frase do treino (dados.json do treino).

O áudio de cada frase é cortado no vale de energia entre cada par de palavras (campo "cortes"), sem partir palavra:
1 palavra (uma fatia por palavra), 2 trios de palavras, 3 bloco (os "blocos" do mapa de prosódia), 4 a frase isolada, 5 as palavras fortes,
6 a mesma frase em três jeitos (neutra, enfatica, emotiva: "jeitos" na frase, cada um com um áudio que existe).
O corte reprova só se cair em áudio com voz: a energia no corte fica mais de 6 dB acima do ponto mais baixo entre o meio das duas palavras
(o limite do Whisper não é verdade: o vale pode ficar dentro dele). Frase do mapa que é a junção de frases seguidas do dados.json vale.
A conferência recebe o mapa de fala (--mapa): toda frase de toda cena dele precisa estar no dados.json, com áudio, o tempo de cada palavra
e as seis fatias; a cena que falta é dita pelo número ("faltou a cena 12").
Com --gravar, grava em cada frase o campo "fatias" (1 a 5) no arquivo dado. Sai com 0 sem acusação e com 1 quando há alguma."""


def fatia(cortes, de, ate):
    return {"de": de, "ate": ate, "ini": cortes[de], "fim": cortes[ate]}


def trios(n):
    grupos = [[i, min(i + TRIO, n)] for i in range(0, n, TRIO)]
    if len(grupos) > 1 and grupos[-1][1] - grupos[-1][0] == 1:
        ultimo = grupos.pop()
        grupos[-1][1] = ultimo[1]
    return grupos


def blocos(frase):
    saida, inicio = [], 0
    for bloco in (frase.get("mapa") or {}).get("blocos") or []:
        saida.append([inicio, inicio + len(bloco.split())])
        inicio += len(bloco.split())
    return saida


def gerar(frase):
    cortes, n = frase["cortes"], len(frase["palavras"])
    return {
        "palavra": [fatia(cortes, i, i + 1) for i in range(n)],
        "trios": [fatia(cortes, de, ate) for de, ate in trios(n)],
        "bloco": [fatia(cortes, de, ate) for de, ate in blocos(frase)],
        "frase": [fatia(cortes, 0, n)],
        "fortes": [fatia(cortes, i, i + 1) for i in frase.get("fortes") or [] if 0 <= i < n],
    }


def _frases(dados):
    for cena in dados.get("cenas", []):
        for ponto in cena.get("pontos", []):
            for frase in ponto.get("frases", []):
                yield cena["cena"], frase


def _defeitos_do_tempo(frase):
    ps, cortes = frase.get("palavras") or [], frase.get("cortes") or []
    if len(cortes) != len(ps) + 1 or any(b <= a for a, b in zip(cortes, cortes[1:])):
        return ["cortes não separam cada par de palavras, em ordem"]
    if any(p["fim"] <= p["inicio"] for p in ps) or any(b["inicio"] < a["fim"] - TOLERANCIA_S for a, b in zip(ps, ps[1:])):
        return ["o tempo das palavras não cresce"]
    return []


def _defeitos_da_frase(frase, pasta, energia):
    audio_do_modelo = frase.get("audio")
    if not audio_do_modelo or not os.path.isfile(os.path.join(pasta, audio_do_modelo)):
        return ["sem o áudio modelo"]
    if not frase.get("palavras") or not frase.get("cortes"):
        return ["sem o tempo de cada palavra"]
    if len(frase["palavras"]) != len(frase["texto"].split()):
        return ["o tempo das palavras não bate com o texto"]
    defeitos = _defeitos_do_tempo(frase)
    if defeitos:
        return defeitos
    tempos, db = energia(os.path.join(pasta, audio_do_modelo))
    em_voz = fatias_corte.cortes_em_voz(frase, tempos, db)[:1]
    if em_voz:
        return [f"o corte {i} cai em áudio com voz, dentro de '{frase['palavras'][i]['t']}' ou da anterior" for i in em_voz]
    fatias = gerar(frase)
    defeitos = [f"sem a fatia {n} ({nome})" for n, nome in ((3, "bloco"), (5, "palavras fortes")) if not fatias["bloco" if n == 3 else "fortes"]]
    jeitos = frase.get("jeitos") or {}
    defeitos += [f"sem o jeito {j} (fatia 6)" for j in JEITOS if not (jeitos.get(j) and os.path.isfile(os.path.join(pasta, jeitos[j])))]
    return defeitos


def _por_texto(dados):
    cenas = {}
    for cena, frase in _frases(dados):
        cenas.setdefault(cena, []).append(frase)
    achadas = {}
    for grupo in cenas.values():
        for de in range(len(grupo)):
            for ate in range(de + 1, min(de + 3, len(grupo)) + 1):
                achadas.setdefault(" ".join(" ".join(f["texto"] for f in grupo[de:ate]).split()), grupo[de:ate])
    return achadas


def conferir(dados, esperadas, pasta, energia=None):
    energia = energia or fatias_corte.energia_do_audio
    por_texto = _por_texto(dados)
    cenas_do_dados = {cena for cena, _ in _frases(dados)}
    achados = [Achado(f"c{cena}", REGRA, f"faltou a cena {cena}: nenhuma frase dela está no dados.json do treino") for cena in sorted({c for c, _, _ in esperadas} - cenas_do_dados)]
    for cena, onde, texto in esperadas:
        if cena not in cenas_do_dados:
            continue
        frases = por_texto.get(" ".join(texto.split()))
        defeitos = ["frase fora do dados.json do treino"] if frases is None else [d for f in frases for d in _defeitos_da_frase(f, pasta, energia)]
        achados += [Achado(onde, REGRA, f"{defeito}: {texto}") for defeito in defeitos]
    audios = Counter(f.get("audio") for _, f in _frases(dados))
    achados += [Achado("dados.json", REGRA, f"mais de uma frase usa o mesmo áudio ({audio}): não dá para ouvir uma frase isolada") for audio, vezes in audios.items() if audio and vezes > 1]
    return achados


def esperadas_do_mapa(mapa):
    return [(cena["cena"], onde, frase) for cena in mapa for onde, ponto in voz.pontos_do_mapa([cena]) for frase in voz.frases_do_ponto(ponto)]


def relatorio(dados, esperadas, achados):
    return [f"{len(esperadas)} frases do mapa; {sum(1 for _ in _frases(dados))} no dados.json", f"ACUSAÇÕES: {len(achados)}", *[f"  {a.onde}: [{a.regra}] {a.detalhe}" for a in achados]]


def _ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="fatias", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("dados", help="dados.json do treino (os áudios ficam ao lado dele)")
    analisador.add_argument("--mapa", required=True, help="mapa_fala.json da parte")
    analisador.add_argument("--gravar", action="store_true", help="grava o campo fatias de cada frase no dados.json")
    argumentos = analisador.parse_args(argv)
    try:
        dados, mapa = _ler(argumentos.dados), _ler(argumentos.mapa)
    except (OSError, ValueError) as erro:
        sys.stderr.write(f"fatias: {erro}\n")
        return 2
    esperadas = esperadas_do_mapa(mapa)
    try:
        achados = conferir(dados, esperadas, os.path.dirname(os.path.abspath(argumentos.dados)))
    except (acustica.ErroAcustico, audio.ErroDeAudio) as erro:
        sys.stderr.write(f"fatias: {erro}\n")
        return 2
    if argumentos.gravar:
        for _, frase in _frases(dados):
            if _defeitos_do_tempo(frase) == [] and frase.get("cortes"):
                frase["fatias"] = gerar(frase)
        with open(argumentos.dados, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo, ensure_ascii=False)
    sys.stdout.write("\n".join(relatorio(dados, esperadas, achados)) + "\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
