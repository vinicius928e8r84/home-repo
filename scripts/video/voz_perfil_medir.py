import argparse
import json
import re
import sys
from collections import Counter

from scripts.video import voz_regras as regras

PAUSA_S = 0.3
FOLGA_DA_FRASE_S = 1.0
JANELA_DO_RECOMECO = 10
PORTUGUES = frozenset(
    "não nao que uma com para você voce então tá né pra mas isso esse essa ele ela mais muito muita como já foi são tem tenho "
    "sou seu sua meu minha queijo aqui também porque está estou vamos gente cara".split()
)
OCUPACAO_MINIMA = 5
PALAVRAS_DE_APOIO = ("so", "just", "okay", "now", "right")
PONTO_FINAL = re.compile(r"[.?!][\"”)]*$")
TOMADA = re.compile(r"^take (\d+|one|two|three|four|five)$")


def ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def palavras_do_arquivo(caminho):
    dados = ler(caminho)
    if isinstance(dados, list):
        return [(p["s"], p["e"], p["w"]) for p in dados]
    return [(p["inicio"], p["fim"], p["palavra"]) for f in dados["frases"] for p in f["palavras"]]


def formas(texto):
    return re.findall(r"[a-z0-9']+", texto.lower().replace("’", "'"))


def frases_do_fluxo(palavras):
    atual, fim_anterior = [], None
    for inicio, fim, palavra in palavras:
        if atual and inicio - fim_anterior >= FOLGA_DA_FRASE_S:
            yield atual
            atual = []
        atual.append((inicio, fim, palavra))
        fim_anterior = fim
        if PONTO_FINAL.search(palavra):
            yield atual
            atual = []
    if atual:
        yield atual


def tem_recomeco(formas_da_frase):
    pares = list(zip(formas_da_frase, formas_da_frase[1:]))
    return any(pares[i] == pares[j] for i in range(len(pares)) for j in range(i + 2, min(len(pares), i + JANELA_DO_RECOMECO + 1)))


def limpa(frase):
    todas = formas(" ".join(p for _i, _f, p in frase))
    return bool(todas) and not set(todas) & PORTUGUES and not TOMADA.match(" ".join(todas)) and not tem_recomeco(todas)


def frases_limpas(arquivos):
    vistas, saida = set(), []
    for caminho in arquivos:
        for frase in frases_do_fluxo(palavras_do_arquivo(caminho)):
            chave = tuple(formas(" ".join(p for _i, _f, p in frase)))
            if limpa(frase) and chave not in vistas:
                vistas.add(chave)
                saida.append(frase)
    return saida


def trechos_sem_pausa(frase):
    tamanhos, atual = [], 1
    for anterior, seguinte in zip(frase, frase[1:]):
        if seguinte[0] - anterior[1] >= PAUSA_S:
            tamanhos.append(atual)
            atual = 1
        else:
            atual += 1
    return tamanhos + [atual]


def percentil(valores, fracao):
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(fracao * len(ordenados)))]


def contracoes(textos):
    juntos = " " + " ".join(textos) + " "
    cheias = sum(len(re.findall(rf"(?<![a-z']){re.escape(f)}(?![a-z'])", juntos)) for f in (*regras.NEGACOES, *regras.AFIRMACOES))
    curtas = sum(len(re.findall(rf"(?<![a-z']){re.escape(c.lower())}(?![a-z'])", juntos)) for c in (*regras.NEGACOES.values(), *regras.AFIRMACOES.values()))
    return curtas, cheias


def perfil_da_fala(arquivos, anterior):
    frases = frases_limpas(arquivos)
    textos = [" ".join(formas(" ".join(p for _i, _f, p in f))) for f in frases]
    tamanhos = [len(t.split()) for t in textos]
    trechos = [n for f in frases for n in trechos_sem_pausa(f)]
    todas = [w for t in textos for w in t.split()]
    contagem = Counter(todas)
    curtas, cheias = contracoes(textos)
    perguntas = sum(1 for f in frases if f[-1][2].rstrip("\"”)").endswith("?"))
    return {
        **{k: v for k, v in anterior.items() if k not in ("fala", "vocabulario")},
        "fala": {
            "frases": len(frases),
            "palavras": len(todas),
            "frase": {"p10": percentil(tamanhos, 0.1), "p25": percentil(tamanhos, 0.25), "p50": percentil(tamanhos, 0.5),
                      "p75": percentil(tamanhos, 0.75), "p90": percentil(tamanhos, 0.9)},
            "sem_pausa": {"pausa_s": PAUSA_S, "p50": percentil(trechos, 0.5), "p90": percentil(trechos, 0.9)},
            "pergunta": round(perguntas / len(frases), 3),
            "com_you": round(sum(1 for t in textos if "you" in t.split()) / len(frases), 3),
            "contracao": round(curtas / (curtas + cheias), 3) if curtas + cheias else None,
            "apoio_por_mil": {w: round(1000 * contagem[w] / len(todas), 1) for w in PALAVRAS_DE_APOIO},
        },
        "vocabulario": sorted(w for w, n in contagem.items() if n >= OCUPACAO_MINIMA),
    }


def main(argv=None):
    analisador = argparse.ArgumentParser(prog="voz_perfil_medir", description="Mede a fala dele e atualiza o voz-perfil.json")
    analisador.add_argument("perfil", help="voz-perfil.json a atualizar")
    analisador.add_argument("transcricoes", nargs="+", help="palavras.json (s, e, w) ou transcrição do Whisper (frases, palavras)")
    argumentos = analisador.parse_args(argv)
    novo = perfil_da_fala(argumentos.transcricoes, ler(argumentos.perfil))
    with open(argumentos.perfil, "w", encoding="utf-8") as arquivo:
        json.dump(novo, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")
    sys.stdout.write(json.dumps(novo["fala"], ensure_ascii=False, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
