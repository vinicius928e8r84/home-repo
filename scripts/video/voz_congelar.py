import hashlib
import json
import os

from scripts.video.voz_texto import ANTIGAS, Achado

REGRAS_DA_APROVACAO = (*ANTIGAS, "prosodia", "tela")


def impressao(entradas):
    texto = json.dumps(entradas, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()


def caminho_da_aprovacao(caminho):
    return os.path.splitext(caminho)[0] + ".sha256"


def conferir(caminho, entradas):
    aprovacao = caminho_da_aprovacao(caminho)
    if not os.path.exists(aprovacao):
        return []
    with open(aprovacao, encoding="utf-8") as arquivo:
        aprovada = arquivo.read().strip()
    if aprovada == impressao(entradas):
        return []
    return [
        Achado(
            caminho, "congelado",
            f"o mapa de prosódia mudou depois de aprovado ({aprovacao}); com a nova aprovação do dono, rode voz --aprovar",
        )
    ]


def aprovar(caminho, entradas, achados):
    abertos = [a for a in achados if a.regra in REGRAS_DA_APROVACAO]
    if not entradas:
        return False, [f"sem mapa de prosódia em {caminho}: nada a congelar"]
    if abertos:
        return False, [f"não congelei: {len(abertos)} problemas das regras antigas ou acusações de prosódia ou tela em aberto"]
    aprovacao = caminho_da_aprovacao(caminho)
    with open(aprovacao, "w", encoding="utf-8") as arquivo:
        arquivo.write(impressao(entradas) + "\n")
    return True, [f"mapa de prosódia aprovado e congelado: {aprovacao}"]
