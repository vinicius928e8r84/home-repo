import json
import os

from scripts.video import candidatas_texto as texto
from scripts.video import folhas_imagem, medir, registro
from scripts.video.candidatas_limiares import COMPLETA_PCT, FOLGA_S
from scripts.video.registro import FERRAMENTA

SEM_PROSODIA = "a prosódia contra o mapa congelado entra com o ticket 18 (medir por palavra forte, pausas e contorno); até lá não há medida"
SEM_PALAVRAS = "nenhuma palavra transcrita no trecho"
CHAVE_DO_ARQUIVO = ("arquivo", "arquivo_final_referenciado")


def palavras_do_trecho(palavras, inicio, fim):
    return [p for p in palavras if p["inicio"] >= inicio - FOLGA_S and p["fim"] <= fim + FOLGA_S]


def com_prosodia_nula(medidas):
    return {**medidas, "prosodia": None, "erro": {**medidas.get("erro", {}), "prosodia": SEM_PROSODIA}}


def medidas_da_tentativa(palavras, frase):
    if not palavras:
        return com_prosodia_nula(medir.anuladas(SEM_PALAVRAS))
    entrada = {"palavras": palavras, "erro_acustico": None}
    return com_prosodia_nula(medir.medidas_de([entrada], medir.Opcoes(roteiro=frase)))


def completude(vocab, previstas, palavras):
    ditas = vocab.formas_ditas(palavras)
    pct = round(100 * texto.cobertura(vocab, previstas, ditas))
    return pct, texto.fecha_a_frase(previstas, ditas) and pct >= COMPLETA_PCT


def avaliar_tentativa(vocab, posicao, tentativa, palavras):
    do_trecho = palavras_do_trecho(palavras, tentativa["inicio"], tentativa["fim"])
    pct, completa = completude(vocab, vocab.frases[posicao], do_trecho)
    return {
        "letra": tentativa["letra"],
        "inicio": tentativa["inicio"],
        "fim": tentativa["fim"],
        "cobertura_pct": pct,
        "completa": completa,
        "medidas": medidas_da_tentativa(do_trecho, vocab.textos[posicao]),
    }


def avaliar(candidatas, palavras):
    vocab = texto.Vocabulario([c["frase"] for c in candidatas["cenas"]])
    return [
        {**{k: c[k] for k in ("id", "cena", "titulo", "frase")},
         "tentativas": [avaliar_tentativa(vocab, i, t, palavras) for t in c["tentativas"]]}
        for i, c in enumerate(candidatas["cenas"])
    ]


def numero(valor, casas=1):
    if valor is None:
        return "sem medida"
    escrito = f"{valor:.{casas}f}"
    return escrito.rstrip("0").rstrip(".") if casas else escrito


def rotulo_da_tentativa(t):
    m = t["medidas"]
    situacao = "frase completa" if t["completa"] else "frase incompleta"
    primeira = f"{t['letra']}   {t['inicio']:.2f} a {t['fim']:.2f} s ({t['fim'] - t['inicio']:.1f} s)   {situacao}, {t['cobertura_pct']} pct das palavras"
    trocas = (m.get("trocas") or {}).get("por_mil")
    segunda = (
        f"{numero(m.get('palavras'), 0)} palavras  |  {numero(m.get('ppm'), 0)} ppm  |  recomeços {numero(m.get('recomecos'))} por min  |  "
        f"pausas 0,5 s {numero(m.get('pausas_05'), 0)}  |  clareza {numero(m.get('clareza_pct'))} pct  |  "
        f"gramática {numero(m.get('gramatica'))} por mil  |  trocas {numero(trocas)} por mil  |  prosódia: sem medida (ticket 18)"
    )
    return primeira + "\n" + segunda


def nome_da_folha(frase):
    return f"c{frase['id']:02d}-f01.jpg"


def gerar(avaliadas, video, pasta):
    for frase in avaliadas:
        if not frase["tentativas"]:
            frase["folha"] = None
            continue
        linhas = [(rotulo_da_tentativa(t), (t["inicio"], t["fim"])) for t in frase["tentativas"]]
        frase["folha"] = os.path.basename(folhas_imagem.gerar_folha(video, linhas, os.path.join(pasta, nome_da_folha(frase))))
    return avaliadas


def nome_do_arquivo(candidatas):
    return next((candidatas[c] for c in CHAVE_DO_ARQUIVO if candidatas.get(c)), None)


def linha_do_registro(frase, tentativa, arquivo):
    return {
        "etapa": "takes", "tipo": "candidata", "quem": "folhas", "arquivo": arquivo,
        "inicio_s": tentativa["inicio"], "fim_s": tentativa["fim"], "frase": frase["id"], "cena": frase["cena"],
        "letra": tentativa["letra"], "cobertura_pct": tentativa["cobertura_pct"], "completa": tentativa["completa"],
        "medidas": tentativa["medidas"],
    }


def registrar(parte, avaliadas, arquivo):
    erros = []
    for frase in avaliadas:
        for tentativa in frase["tentativas"]:
            linha = registro.montar(parte, {}, linha_do_registro(frase, tentativa, arquivo))
            erros += registro.anexar(parte, linha)
    return erros


def escrever(avaliadas, candidatas, pasta):
    os.makedirs(pasta, exist_ok=True)
    corpo = {
        "ferramenta": FERRAMENTA,
        "arquivo": nome_do_arquivo(candidatas),
        "frases": len(avaliadas),
        "tentativas": sum(len(f["tentativas"]) for f in avaliadas),
        "folhas": avaliadas,
    }
    with open(os.path.join(pasta, "folhas.json"), "w", encoding="utf-8") as arquivo:
        json.dump(corpo, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")
    return corpo


def resumo(corpo):
    com_folha = sum(1 for f in corpo["folhas"] if f.get("folha"))
    return f"{com_folha} folhas, {corpo['tentativas']} tentativas em {corpo['frases']} frases"
