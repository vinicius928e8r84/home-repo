import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
HOJE = {"fora_do_padrao": [], "traco_px": None, "letra_px": 21.0, "contraste_leitura": 6.9, "contraste_titulo": 5.0, "fundo": "10 e 10", "fantasma": "sobra 1,2 s"}
LINHAS = [
    ("Cores do padrão", "toda forma e letra usa só as cores e os recheios da paleta, com traço e letra à mão", "fora_do_padrao", None),
    ("Espessura mínima", "traço de pelo menos {traco_px} px no quadro de 1080 linhas", "traco_px", "min"),
    ("Letra mínima", "letra de pelo menos {letra_px} px no quadro", "letra_px", "min"),
    ("Contraste do texto", "texto de leitura com pelo menos {contraste_leitura} para 1 contra o que está atrás dele", "contraste_leitura", "min"),
    ("Contraste do título", "título com pelo menos {contraste_titulo} para 1", "contraste_titulo", "min"),
    ("Mesmo fundo do motion", "o fundo do mapa e o do motion diferem em até {fundo_tolerancia} de 255", "fundo", None),
    ("Nada fantasma", "antes da hora de cada peça, o lugar dela no vídeo é igual ao desenho sem ela; depois que o mapa sai, nada dele sobra (diferença média de até {fantasma_tolerancia} de 255)", "fantasma", None),
]


def numero(v):
    return f"{v:g}".replace(".", ",")


def celula(chave, modo, m, minimos):
    if chave == "fora_do_padrao":
        return ("passa", False) if not m[chave] else (", ".join(m[chave]), True)
    if chave == "fundo":
        if "fundo" in m:
            return m["fundo"], False
        a, b = m["fundo_mapa"][0], m["fundo_motion"][0]
        return f"{a} e {b}", abs(a - b) > minimos["fundo_tolerancia"]
    if chave == "fantasma":
        if "fantasma" in m:
            return m["fantasma"], True
        pior = max(m["fantasma_antes"], m["fantasma_depois"])
        return numero(pior), pior > minimos["fantasma_tolerancia"]
    if m[chave] is None:
        return "não tem formas", False
    return numero(m[chave]), m[chave] < minimos[chave]


def travas(medidas):
    minimos, linhas = medidas["minimos"], []
    for nome, regra, chave, modo in LINHAS:
        celulas = "".join(f'<td class="ruim">{t}</td>' if ruim else f"<td>{t}</td>" for t, ruim in (celula(chave, modo, m, minimos) for m in [HOJE] + medidas["variantes"]))
        linhas.append(f"<tr><td>{nome}</td><td>{regra.format(**{k: numero(v) for k, v in minimos.items()})}</td>{celulas}</tr>")
    return "\n".join(linhas)


def gravar(medidas, destino):
    texto = (AQUI / "pagina.html").read_text().replace("{{TRAVAS}}", travas(json.loads(medidas.read_text())))
    (destino / "index.html").write_text(texto)


if __name__ == "__main__":
    gravar(Path(sys.argv[1]), Path(sys.argv[2]))
