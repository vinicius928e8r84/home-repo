import asyncio
import json
import os
import sys

from scripts.video import audio, fala, transcricao
from scripts.video.limiares import LIMIARES
from scripts.video.prototipo_treino import config, divergencia, referencia, sintese

ORIGEM = ("antiga", "dados.json")
MAPA_DE_FALA = ("antiga", "mapa_fala.json")
CAMPOS_DA_DICA = ("word", "respell", "ipa", "tip")


def ler(*partes):
    with open(config.caminho(*partes), encoding="utf-8") as arquivo:
        return json.load(arquivo)


def dicas_por_ponto(mapa_de_fala):
    achadas = {}
    for cena in mapa_de_fala:
        for i, ponto in enumerate(cena["pontos"], 1):
            ditas = (ponto.get("en") or {}).get("say") or []
            achadas[f"c{cena['cena']}-p{i}"] = [{c: d.get(c) for c in CAMPOS_DA_DICA} for d in ditas]
    return achadas


def frase_medida(base, texto, marcas, pasta):
    wav = audio.extrair(base + ".mp3", os.path.join(pasta, "modelo.wav"), 0)
    return referencia.medir(texto, marcas, wav)


async def frases_do_ponto(ponto, pasta, falante):
    prontas = []
    for i, frase in enumerate(ponto["frases"], 1):
        identidade = f"{ponto['id']}-f{i}"
        texto = frase["texto"].strip()
        marcas = await sintese.garantir(texto, config.caminho("voz", identidade), falante)
        medida = frase_medida(config.caminho("voz", identidade), texto, marcas, pasta)
        prontas.append({"id": identidade, "audio": f"voz/{identidade}.mp3", "ponte": bool(frase.get("ponte")), **medida})
    return prontas


async def ponto_pronto(ponto, dicas, pasta, falante):
    return {
        "id": ponto["id"], "titulo": ponto["titulo"], "ideia": ponto.get("ideia") or "",
        "instrucao": ponto.get("instrucao") or "", "reserva": ponto.get("reserva") or "",
        "dicas": dicas.get(ponto["id"], []),
        "frases": await frases_do_ponto(ponto, pasta, falante),
    }


async def montar(falante=sintese.falante_do_edge):
    dicas = dicas_por_ponto(ler(*MAPA_DE_FALA))
    escolhidas = [c for c in ler(*ORIGEM) if str(c["cena"]) in {str(n) for n in config.CENAS}]
    os.makedirs(config.caminho("voz"), exist_ok=True)
    cenas = []
    with audio.pasta_de_trabalho() as pasta:
        for cena in escolhidas:
            pontos = [await ponto_pronto(p, dicas, pasta, falante) for p in cena["unidades"]]
            cenas.append({"cena": int(cena["cena"]), "titulo": cena["titulo"], "tela": cena.get("tela") or "", "pontos": pontos})
    return {
        "prototipo": "treino de fala v2, descartável", "voz": config.VOZ, "velocidade": config.VELOCIDADE,
        "escuta": {"modelo": transcricao.MODELO, "conta": transcricao.COMPUTE_TYPE, "certeza_minima": fala.CERTEZA_MINIMA},
        "limiares": LIMIARES, "divergencia": divergencia.LIMIARES_USADOS, "cenas": cenas,
    }


def main():
    dados = asyncio.run(montar())
    destino = config.caminho("dados.json")
    with open(destino, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
    frases = sum(len(p["frases"]) for c in dados["cenas"] for p in c["pontos"])
    sys.stdout.write(f"{destino}: {len(dados['cenas'])} cenas, {frases} frases\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
