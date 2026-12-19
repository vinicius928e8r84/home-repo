from __future__ import annotations

import argparse
import asyncio
import json
import os
import shutil
import sys
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from scripts.video import dificeis_do_treino
from scripts.video.prototipo_kit import marcas
from scripts.video.prototipo_kit import montar as kit
from scripts.video.prototipo_treino3 import erros, escada, ligado, voz

AQUI = Path(__file__).resolve().parent
PASTA = Path(os.environ.get("TREINO_V3_PASTA", os.path.expanduser("~/video-dados/treino-v3")))
HISTORICO = Path("/home/factory/video-dados/treino-v2")
SAIDA = Path("/tmp/protos-web/treino-v3")
DO_KIT = ("marcas.js", "cobrir.js", "base.css")


class TreinoInvalido(ValueError):
    pass


class Fontes(NamedTuple):
    base: dict
    proprio: dict
    antigo: dict
    tentativas: list
    dificeis: frozenset


@dataclass
class Montagem:
    saida: Path
    pasta: Path
    historico: Path
    base: Path
    falante: object
    medir_t: bool = True
    nome: str = voz.VOZ


def duracao_da_onda(caminho: Path) -> float:
    with wave.open(str(caminho)) as arquivo:
        return round(arquivo.getnframes() / arquivo.getframerate(), 3)


def frase_do_treino(frase: dict, som: dict, lista: list[dict]) -> dict:
    linhas = [[i for i in marcas.linha(texto) if "peca" not in i] for texto in frase["linhas"]]
    itens = escada.em_fila(linhas)
    try:
        tempos = ligado.casar(itens, som["marcas"])
        bordas = ligado.fronteiras(itens, som["marcas"])
    except ligado.VozDesalinhada as erro:
        raise TreinoInvalido(f"{frase['id']}: {erro}") from erro
    saida = {
        "id": frase["id"],
        "itens": [i for i in itens if "quebra" not in i],
        "audio": f"voz/{frase['id']}.wav",
        "lenta": f"voz/{frase['id']}-lenta.wav",
        "duracao": som["duracao"],
        "fatias": escada.fatias(tempos, som["duracao"]),
        "grupos": escada.grupos(itens),
        "pausa": escada.pausa_do_fim(itens),
        "soltos": [f["i"] for f in ligado.soltos(bordas)],
        "erros": erros.onde(marcas.palavras(itens), lista),
        "fronteiras": bordas,
    }
    if som.get("curvas"):
        saida["flaps"] = ligado.flaps(itens, som["marcas"], som["curvas"])
    return saida


def cena_do_treino(cena: dict, modelo: dict, sons: dict, lista: list[dict]) -> dict:
    antigos = {p["id"]: p for p in modelo["pontos"]}
    pontos = []
    for ponto in cena["pontos"]:
        antigo = antigos.get(ponto["id"], {})
        titulo, ideia = ponto.get("titulo") or antigo.get("titulo"), ponto.get("ideia") or antigo.get("ideia")
        if not titulo or not ideia:
            raise TreinoInvalido(f"{ponto['id']}: o ponto não tem título e ideia no kit nem no treino antigo")
        frases = [frase_do_treino(f, sons[f["id"]], lista) for f in ponto["frases"]]
        pontos.append({"id": ponto["id"], "titulo": titulo, "ideia": ideia, "frases": frases})
    frases = [f for p in pontos for f in p["frases"]]
    palavras = sum(len(f["fatias"]) for f in frases)
    falado = sum(f["fatias"][-1][1] - f["fatias"][0][0] for f in frases)
    usados = sorted({n for f in frases for n in f["erros"].values()})
    for frase in frases:
        frase["erros"] = {i: usados.index(n) for i, n in frase["erros"].items()}
    return {
        "cena": cena["cena"],
        "titulo": cena.get("titulo") or modelo["titulo"],
        "cobrir": kit.cobrir_da_cena(cena),
        "erros": [lista[n] for n in usados],
        "pontos": pontos,
        "palavras": palavras,
        "segundos": round(falado + sum(f["pausa"] for f in frases), 1),
        "ppm": round(palavras / falado * 60),
    }


def treino(fontes: Fontes, sons: dict, nome: str = voz.VOZ) -> dict:
    base, proprio, antigo, tentativas, dificeis = fontes
    modelos = {c["cena"]: c for c in antigo["cenas"]}
    dicas = {**base.get("dicas", {}), **proprio.get("dicas", {})}
    cenas = []
    for cena in base["cenas"]:
        if cena["cena"] not in modelos:
            raise TreinoInvalido(f"cena {cena['cena']}: não está no dados.json do treino antigo")
        modelo = modelos[cena["cena"]]
        cenas.append(cena_do_treino(cena, modelo, sons, erros.erros_da_cena(modelo, tentativas, dicas, dificeis)))
    frases = [f for c in cenas for p in c["pontos"] for f in p["frases"]]
    medida = ligado.resumo(frases)
    for frase in frases:
        frase.pop("fronteiras")
        frase.pop("flaps", None)
    return {
        "prototipo": proprio["prototipo"],
        "bloco": base["bloco"],
        "faixa": proprio["faixa"],
        "curvas": os.environ.get("TREINO_CURVAS") or proprio["curvas"],
        "voz": {"nome": nome, "velocidade": voz.VELOCIDADE, "lenta": voz.LENTA},
        "classes": [{**c, "exemplo": marcas.linha(c["exemplo"])} for c in base["classes"]],
        "medida": medida,
        "cenas": cenas,
    }


def textos(base: dict) -> dict[str, str]:
    return {f["id"]: marcas.simples(f["linhas"]) for c in base["cenas"] for p in c["pontos"] for f in p["frases"]}


def sons_do_treino(base: dict, pedido: Montagem) -> dict:
    pasta, saida, falante, nome = pedido.pasta, pedido.saida, pedido.falante, pedido.nome
    (pasta / "voz" / nome).mkdir(parents=True, exist_ok=True)
    (saida / "voz").mkdir(parents=True, exist_ok=True)
    sons = {}
    for ident, texto in textos(base).items():
        guardado = pasta / "voz" / nome / ident
        marcas_da_voz = asyncio.run(voz.garantir(texto, guardado, falante, nome))
        onda = voz.onda(guardado.with_suffix(".mp3"), saida / "voz" / f"{ident}.wav")
        voz.onda(guardado.with_suffix(".mp3"), saida / "voz" / f"{ident}-lenta.wav", voz.LENTA)
        sons[ident] = {"marcas": marcas_da_voz, "duracao": duracao_da_onda(onda)}
        if pedido.medir_t:
            from scripts.video import acustica

            sons[ident]["curvas"] = acustica.curvas(acustica.carregar_som(str(onda)))
    for velho in (saida / "voz").iterdir():
        if velho.name.removesuffix(".wav").removesuffix("-lenta") not in sons:
            velho.unlink()
    return sons


def montar(pedido: Montagem) -> dict:
    saida, historico = pedido.saida, pedido.historico
    kit_lido = kit.ler_kit(pedido.base)
    proprio = json.loads((AQUI / "treino.json").read_text("utf-8"))
    antigo = json.loads((historico / "dados.json").read_text("utf-8"))
    tentativas = [json.loads(linha) for linha in (historico / "tentativas.jsonl").read_text("utf-8").splitlines() if linha.strip()]
    sons = sons_do_treino(kit_lido, pedido)
    pronto = treino(Fontes(kit_lido, proprio, antigo, tentativas, dificeis_do_treino.formas(historico)), sons, pedido.nome)
    (saida / "fontes").mkdir(parents=True, exist_ok=True)
    for arquivo in (AQUI / "web").iterdir():
        shutil.copyfile(arquivo, saida / arquivo.name)
    for arquivo in DO_KIT:
        shutil.copyfile(kit.AQUI / "web" / arquivo, saida / arquivo)
    for arquivo in kit.FONTES:
        shutil.copyfile(historico / "fontes" / arquivo, saida / "fontes" / arquivo)
    texto = json.dumps(pronto, ensure_ascii=False, separators=(",", ":"))
    (saida / "dados.js").write_text(f"window.TREINO = {texto};\n", "utf-8")
    (saida / "medida.json").write_text(json.dumps(pronto["medida"], ensure_ascii=False, indent=2) + "\n", "utf-8")
    return pronto


def main(args: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(prog="python -m scripts.video.prototipo_treino3.montar", description="Monta a página do treino v3 do bloco D (protótipo descartável).")
    leitor.add_argument("--saida", type=Path, default=SAIDA)
    leitor.add_argument("--pasta", type=Path, default=PASTA)
    leitor.add_argument("--historico", type=Path, default=HISTORICO)
    leitor.add_argument("--kit", type=Path, default=kit.AQUI / "bloco_d.json")
    leitor.add_argument("--voz", default=voz.VOZ)
    leitor.add_argument("--sem-rede", action="store_true")
    opcoes = leitor.parse_args(args)
    try:
        falante = None if opcoes.sem_rede else voz.falante_do_edge(opcoes.voz)
        pronto = montar(Montagem(opcoes.saida, opcoes.pasta, opcoes.historico, opcoes.kit, falante, nome=opcoes.voz))
    except (TreinoInvalido, erros.SemDica, kit.KitInvalido, marcas.MarcaInvalida, voz.ErroDeVoz, OSError) as erro:
        sys.stderr.write(f"treino não montado: {erro}\n")
        return 1
    for cena in pronto["cenas"]:
        nomes = ", ".join(e["palavra"] for e in cena["erros"])
        sys.stdout.write(f"cena {cena['cena']}: {len(cena['pontos'])} pontos, {cena['palavras']} palavras a {cena['ppm']} por minuto, {len(cena['cobrir'])} itens a cobrir, palavras a cuidar: {nomes}\n")
    m = pronto["medida"]
    sys.stdout.write(f"voz {opcoes.voz}: {m['ligados']} de {m['elos']} ligações marcadas saem ligadas; {m['flaps_ditos']} de {m['flaps']} t rápidos no fim de palavra saem rápidos\n")
    for solto in m["soltos"]:
        sys.stdout.write(f"  solta: {solto['par']} em {solto['frase']} ({round(solto['vao_s'] * 1000)} ms entre as duas palavras)\n")
    sys.stdout.write(f"treino em {opcoes.saida}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
