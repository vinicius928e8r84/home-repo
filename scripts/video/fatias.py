import argparse
import json
import os
import sys
from itertools import pairwise

from scripts.freios import saida_utf8
from scripts.video import audio, fatias_corte, fatias_gerar, fatias_sintese, voz
from scripts.video.voz_texto import Achado

REGRA = "treino-com-fatias"
JEITOS = ("neutra", "enfatica", "emotiva")
TOLERANCIA_S = 0.02
USO = """Gera e confere as fatias 1 a 6 do áudio modelo de cada frase do treino (dados.json do treino).

O áudio de cada frase é cortado no vão entre cada par de palavras (campo "cortes"), sem partir palavra:
1 palavra (uma fatia por palavra), 2 trios de palavras, 3 bloco (os "blocos" do mapa de prosódia), 4 a frase isolada, 5 as palavras fortes,
6 a mesma frase em três jeitos (neutra, enfatica, emotiva: "jeitos" na frase, cada um com um áudio que existe).
A trava mede o corte com duas medidas que não são as do gerador, a partir do tempo que o Whisper deu às palavras da tomada (campo "whisper",
posto por scripts.video.fatias_whisper) e do próprio áudio. O corte reprova se (a) cai mais de 40 ms para dentro de uma palavra do Whisper
ou (b) o áudio nele (RMS de uma janela de 30 ms) fica a menos de 25 dB abaixo da mediana da fala da tomada.
Frase do mapa que é a junção de frases seguidas do dados.json vale.
A conferência recebe o mapa de fala (--mapa): toda frase de toda cena dele precisa estar no dados.json, com áudio, o tempo de cada palavra
e as seis fatias; a cena que falta é dita pelo número ("faltou a cena 12").
Com --refazer-cortes, antes de conferir, refaz o campo "cortes" de cada frase: o ponto de menor energia no vão entre as palavras.
Com --gravar, grava em cada frase o campo "fatias" (1 a 5). A fatia cujo corte não passa nas duas medidas não é cortada: com --sintetizar ela vira um
áudio próprio do edge-tts (mesma voz e velocidade do dados.json, guardado em voz/fatias/ por texto), que a trava confere também: começo e fim em silêncio e nenhuma palavra cortada.
Sai com 0 sem acusação e com 1 quando há alguma."""


def _frases(dados):
    for cena in dados.get("cenas", []):
        for ponto in cena.get("pontos", []):
            for frase in ponto.get("frases", []):
                yield cena["cena"], frase


def _defeitos_do_tempo(frase):
    ps, cortes = frase.get("palavras") or [], frase.get("cortes") or []
    if len(cortes) != len(ps) + 1 or any(b <= a for a, b in pairwise(cortes)):
        return ["cortes não separam cada par de palavras, em ordem"]
    if any(p["fim"] <= p["inicio"] for p in ps) or any(b["inicio"] < a["fim"] - TOLERANCIA_S for a, b in pairwise(ps)):
        return ["o tempo das palavras não cresce"]
    return []


def _whisper_do_clip(caminho):
    try:
        with open(caminho + ".json", encoding="utf-8") as arquivo:
            return json.load(arquivo).get("whisper") or []
    except (OSError, ValueError):
        return []


def _defeitos_da_fatia(frase, fatia, medir):
    ps = frase["palavras"]
    nome = f"fatia {fatia['de']}-{fatia['ate']} ('{' '.join(p['t'] for p in ps[fatia['de']:fatia['ate']])}')"
    return [f"{nome}: {d}" for d in medir(fatia)]


def _medidor(frase, pasta, sinal):
    sinal_da_frase = sinal(os.path.join(pasta, frase["audio"]))
    whisper = frase["whisper"]
    mediana = fatias_corte.mediana_da_fala(sinal_da_frase, whisper)

    def proprio(fatia):
        caminho = os.path.join(pasta, fatia["audio"])
        if not os.path.isfile(caminho):
            return [f"o áudio próprio {fatia['audio']} não existe"]
        do_clip = _whisper_do_clip(caminho)
        if not do_clip:
            return ["o áudio próprio ainda não passou pelo Whisper (rode fatias_whisper)"]
        return fatias_corte.defeitos_do_audio_proprio(do_clip, sinal(caminho))

    def cortada(fatia):
        achados = []
        for lado, t in (("começo", fatia["ini"]), ("fim", fatia["fim"])):
            achados += [f"o corte do {lado} em {t:.3f} s {d}" for d in fatias_corte.defeitos_do_corte(whisper, sinal_da_frase, mediana, t)]
        return achados

    return lambda fatia: proprio(fatia) if fatia.get("audio") else cortada(fatia)


def _defeitos_dos_dados(frase, pasta):
    audio_do_modelo = frase.get("audio")
    if not audio_do_modelo or not os.path.isfile(os.path.join(pasta, audio_do_modelo)):
        return ["sem o áudio modelo"]
    if not frase.get("palavras") or not frase.get("cortes"):
        return ["sem o tempo de cada palavra"]
    if len(frase["palavras"]) != len(frase["texto"].split()):
        return ["o tempo das palavras não bate com o texto"]
    if not frase.get("whisper"):
        return ["sem o tempo do Whisper desta tomada (rode python -m scripts.video.fatias_whisper dados.json)"]
    return _defeitos_do_tempo(frase) or ([] if frase.get("fatias") else ["sem as fatias gravadas (rode fatias --gravar)"])


def _defeitos_da_frase(frase, pasta, sinal):
    defeitos = _defeitos_dos_dados(frase, pasta)
    if defeitos:
        return defeitos
    fatias = frase["fatias"]
    defeitos = [f"sem a fatia {n} ({nome})" for n, nome, chave in ((3, "bloco", "bloco"), (5, "palavras fortes", "fortes")) if not fatias.get(chave)]
    medir = _medidor(frase, pasta, sinal)
    defeitos += [d for grupo in fatias.values() for fatia in grupo for d in _defeitos_da_fatia(frase, fatia, medir)]
    jeitos = frase.get("jeitos") or {}
    defeitos += [f"sem o jeito {j} (fatia 6)" for j in JEITOS if not (jeitos.get(j) and os.path.isfile(os.path.join(pasta, jeitos[j])))]
    return list(dict.fromkeys(defeitos))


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


def conferir(dados, esperadas, pasta, sinal=None):
    sinal = sinal or fatias_corte.sinal_do_audio
    por_texto = _por_texto(dados)
    cenas_do_dados = {cena for cena, _ in _frases(dados)}
    achados = [Achado(f"c{cena}", REGRA, f"faltou a cena {cena}: nenhuma frase dela está no dados.json do treino") for cena in sorted({c for c, _, _ in esperadas} - cenas_do_dados)]
    for cena, onde, texto in esperadas:
        if cena not in cenas_do_dados:
            continue
        frases = por_texto.get(" ".join(texto.split()))
        defeitos = ["frase fora do dados.json do treino"] if frases is None else [d for f in frases for d in _defeitos_da_frase(f, pasta, sinal)]
        achados += [Achado(onde, REGRA, f"{defeito}: {texto}") for defeito in defeitos]
    return achados


def _sintese(dados, pasta, sinal):
    voz_do_treino, velocidade = dados.get("voz"), dados.get("velocidade")
    if not voz_do_treino or not velocidade:
        raise fatias_sintese.ErroDeSintese("o dados.json não diz a voz e a velocidade do áudio modelo (campos voz e velocidade)")

    def sintese(texto):
        relativo = fatias_sintese.sintetizar(texto, pasta, (voz_do_treino, velocidade))
        clip = sinal(os.path.join(pasta, relativo))
        return relativo, round(len(clip[0]) / clip[1], 3)

    return sintese


def preparar(dados, pasta, opcoes, sinal=None):
    refazer, gravar, sintetizar = opcoes
    sinal = sinal or fatias_corte.sinal_do_audio
    sintese = _sintese(dados, pasta, sinal) if sintetizar else None
    for _, frase in _frases(dados):
        if refazer and fatias_gerar.pode_refazer(frase, pasta):
            fatias_gerar.refazer_cortes(frase, sinal(os.path.join(pasta, frase["audio"])))
        if gravar and _defeitos_do_tempo(frase) == [] and frase.get("cortes"):
            limpos = fatias_gerar.limpos_da_frase(frase, sinal(os.path.join(pasta, frase["audio"]))) if frase.get("whisper") else None
            frase["fatias"] = fatias_gerar.gerar(frase, limpos, sintese)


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
    analisador.add_argument("--refazer-cortes", action="store_true", help="refaz o campo cortes de cada frase com Whisper, no vão entre as palavras")
    analisador.add_argument("--gravar", action="store_true", help="grava o campo fatias de cada frase no dados.json")
    analisador.add_argument("--sintetizar", action="store_true", help="com --gravar, a fatia que não tem vão limpo vira um áudio próprio do edge-tts (mesma voz e velocidade, em cache por texto)")
    argumentos = analisador.parse_args(argv)
    try:
        dados, mapa = _ler(argumentos.dados), _ler(argumentos.mapa)
    except (OSError, ValueError) as erro:
        sys.stderr.write(f"fatias: {erro}\n")
        return 2
    esperadas = esperadas_do_mapa(mapa)
    pasta = os.path.dirname(os.path.abspath(argumentos.dados))
    try:
        if argumentos.gravar or argumentos.refazer_cortes:
            preparar(dados, pasta, (argumentos.refazer_cortes, argumentos.gravar, argumentos.sintetizar))
            with open(argumentos.dados, "w", encoding="utf-8") as arquivo:
                json.dump(dados, arquivo, ensure_ascii=False)
        achados = conferir(dados, esperadas, pasta)
    except (audio.ErroDeAudio, fatias_sintese.ErroDeSintese) as erro:
        sys.stderr.write(f"fatias: {erro}\n")
        return 2
    sys.stdout.write("\n".join(relatorio(dados, esperadas, achados)) + "\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
