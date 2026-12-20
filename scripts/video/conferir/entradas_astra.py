import difflib
import json
import re
import sys
import time
from pathlib import Path

ANTES_S = 0.18
FOLGA_S = 0.3
JANELA_SEM_PECA_S = 12.0
USO = "python -m scripts.video.conferir.entradas_astra PASTA_P2 LEGENDAS.ass [JANELAS.json]"
JUNTAS = {("sixty", "6"): "66", ("fifty", "eight"): "58", ("perpetual", "miner"): "perpetualminer"}
NUMEROS = dict(zip("six ten sixteen twenty thirty fiftyeight sixtysix four one two".split(), "6 10 16 20 30 58 66 4 1 2".split()))


def limpa(palavra):
    return palavra.strip('.,!?:;"()“”').lower().replace("-", "")


def ficha(palavra):
    return NUMEROS.get(limpa(palavra), limpa(palavra))


def segundos(texto):
    total = 0.0
    for parte in texto.split(":"):
        total = total * 60 + float(parte)
    return total


def palavras_do_ass(ass):
    for linha in Path(ass).read_text(encoding="utf-8-sig").splitlines():
        campos = linha.split(",", 9)
        if not linha.startswith("Dialogue:") or not campos[3].startswith("Fala"):
            continue
        achou = re.search(r"\\u1[^}]*}(?:{[^}]*})*([^{]+)", campos[-1])
        if not achou:
            raise ValueError(f"evento Fala sem palavra sublinhada: {linha}")
        yield from ((segundos(campos[1]), ficha(p)) for p in achou[1].split())


def palavras_na_janela(palavras, ini, fim):
    vistas = []
    for t, p in sorted(palavras, key=lambda x: x[0]):
        if not ini <= t < fim:
            continue
        if vistas and (vistas[-1][1], p) in JUNTAS:
            vistas[-1] = (vistas[-1][0], JUNTAS[(vistas[-1][1], p)])
        else:
            vistas.append((t, p))
    return vistas


def tempos_das_falas(falas, vistas):
    ref = [(i, j, ficha(w)) for i, fala in enumerate(falas) for j, w in enumerate(fala.split())]
    par = difflib.SequenceMatcher(None, [r[2] for r in ref], [v[1] for v in vistas], autojunk=False)
    return {(ref[a + k][0], ref[a + k][1]): vistas[b + k][0] for a, b, n in par.get_matching_blocks() for k in range(n)}


def posicao_da_palavra(fala, palavra, ocorrencia):
    achadas = [j for j, w in enumerate(fala.split()) if limpa(w) == limpa(palavra)]
    return achadas[ocorrencia - 1] if 0 < ocorrencia <= len(achadas) else None


def entradas_da_cena(cena, palavras, janelas, antes=ANTES_S):
    falas, entradas = cena
    entra, sem_palavra = {}, []
    for ini, fim in janelas:
        tempos = tempos_das_falas(falas, palavras_na_janela(palavras, ini, fim))
        for e in entradas:
            j = posicao_da_palavra(falas[e["fala"]], e["palavra"], e["ocorrencia"])
            if (e["fala"], j) in tempos and e["peca"] not in entra:
                entra[e["peca"]] = (max(ini, tempos[e["fala"], j] - antes), tempos[e["fala"], j], (ini, fim))
    for e in entradas:
        if e["peca"] not in entra:
            sem_palavra.append(f"cena {{n}}: a peça “{e['peca']}” espera a palavra “{e['palavra']}” (ocorrência {e['ocorrencia']}, fala {e['fala']}) e ela não está no ASS dentro da janela: foi cortada na edição?")
    return entra, sem_palavra


def problemas_da_cena(n, entra, sem_palavra):
    achados = [f.format(n=n) for f in sem_palavra]
    for peca, (entrada, palavra, _) in sorted(entra.items()):
        if abs(entrada - palavra) > FOLGA_S + 1e-9:
            achados.append(f"cena {n}: a peça “{peca}” entra em {entrada * 1000:.0f} ms e a palavra fala em {palavra * 1000:.0f} ms: {abs(entrada - palavra) * 1000:.0f} ms de diferença, o teto é {FOLGA_S * 1000:.0f} ms")
    for ini, fim in sorted({x[2] for x in entra.values()}):
        marcas = [ini, *sorted(v[0] for v in entra.values() if v[2] == (ini, fim)), fim]
        for a, b in zip(marcas, marcas[1:]):
            if b - a > JANELA_SEM_PECA_S + 1e-9:
                achados.append(f"cena {n}: {(b - a) * 1000:.0f} ms sem peça nova entre {a * 1000:.0f} e {b * 1000:.0f} ms (o teto é {JANELA_SEM_PECA_S * 1000:.0f} ms)")
    return achados


def conferir_entradas(pasta, ass, janelas, antes=ANTES_S):
    roteiro = json.loads((Path(pasta) / "roteiro-parte-2.json").read_text(encoding="utf-8"))["cenas"]
    palavras, achados = list(palavras_do_ass(ass)), []
    for n, caixas in sorted(janelas.items(), key=lambda x: int(x[0])):
        falas = [f["texto"] for f in roteiro[n]["falas"]]
        entradas = json.loads((Path(pasta) / "entradas" / f"cena-{int(n):02}.json").read_text(encoding="utf-8"))
        achados += problemas_da_cena(n, *entradas_da_cena((falas, entradas), palavras, caixas, antes))
    return achados


def main(pasta, ass, janelas=None):
    t0 = time.perf_counter()
    janelas = json.loads(Path(janelas or Path(pasta) / "previa" / "janelas.json").read_text(encoding="utf-8"))
    achados = conferir_entradas(pasta, ass, janelas)
    print(f"entradas do Astra: {len(achados)} problema(s)", *achados, sep="\n  ")
    print(f"checagem: {(time.perf_counter() - t0) * 1000:.1f} ms")
    return int(bool(achados))


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]) if 3 <= len(sys.argv) <= 4 else print(USO) or 2)
