import hashlib
import json
import os
from dataclasses import dataclass, field

FALAS_PADRAO = "falas-aprovadas.json"
LISTAS = ("soltas", "animacoes", "visuais", "remocoes")
CONGELAR = "rode: python -m scripts.video conferir --congelar --aprovado <aprovado.json>"


@dataclass
class Aprovado:
    caminho: str
    edicao: dict
    soltas: list
    animacoes: list
    visuais: list
    remocoes: list
    falas: list
    problemas: list = field(default_factory=list)
    ouvidas: dict = field(default_factory=dict)

    def removidos(self):
        return {str(r.get("alvo")) for r in self.remocoes}

    def problemas_de(self, lista):
        return [p for p in self.problemas if p.startswith(f"{lista}/")]


def ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
    except (OSError, ValueError) as erro:
        raise ValueError(f"não consegui ler {caminho}: {erro}") from erro
    if not isinstance(dados, dict):
        raise ValueError(f"{caminho}: o aprovado.json precisa ser um objeto com as listas edicao_aprovada, soltas, animacoes, visuais e remocoes")
    return dados


def sha256_do_arquivo(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(1 << 20), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def problema_da_fonte(entrada, pasta):
    fonte = entrada.get("fonte")
    arquivo = fonte.get("arquivo") if isinstance(fonte, dict) else None
    if not arquivo:
        return "sem fonte: diga o arquivo com a resposta do dono e a data"
    if not os.path.isfile(os.path.join(pasta, os.path.expanduser(arquivo))):
        return f"a fonte {arquivo} não existe"
    return None


def nome_da_entrada(lista, entrada, posicao):
    return f"{lista}/{entrada.get('id') or entrada.get('alvo') or '#' + str(posicao + 1)}"


def problemas_da_lista(lista, entradas, pasta):
    achados, vistos = [], set()
    for posicao, entrada in enumerate(entradas):
        nome = nome_da_entrada(lista, entrada, posicao)
        problema = problema_da_fonte(entrada, pasta)
        if problema:
            achados.append(f"{nome}: {problema}")
        if nome in vistos:
            achados.append(f"{nome}: id repetido")
        vistos.add(nome)
    return achados


def problemas_das_soltas(soltas):
    achados = []
    for posicao, solta in enumerate(soltas):
        if not str(solta.get("texto") or "").strip():
            achados.append(f"{nome_da_entrada('soltas', solta, posicao)}: sem texto")
    return achados


def ids_por_lista(listas, falas):
    ids = {lista: {str(e.get("id")) for e in listas[lista]} for lista in LISTAS[:3]}
    ids["falas"] = {str(f.get("n")) for f in falas}
    return ids


def problemas_dos_alvos(remocoes, ids, congeladas):
    achados = []
    for remocao in remocoes:
        alvo = str(remocao.get("alvo") or "")
        lista, _, id_ = alvo.partition("/")
        sem_como_saber = lista == "falas" and not congeladas
        if not sem_como_saber and (lista not in ids or id_ not in ids[lista]):
            achados.append(f"remocoes/{alvo}: o alvo não existe (esperado lista/id, com lista em soltas, animacoes, visuais ou falas)")
    return achados


def carregar_falas(edicao, pasta):
    nome = edicao.get("falas")
    if not isinstance(nome, str) or not nome.endswith(".json"):
        return [], {}, f"edicao_aprovada.falas precisa ser o nome do arquivo das falas congeladas (por exemplo {FALAS_PADRAO}); {CONGELAR}"
    caminho = os.path.join(pasta, nome)
    if not os.path.isfile(caminho):
        return [], {}, f"as falas da edição aprovada ainda não foram congeladas ({nome} não existe); {CONGELAR}"
    try:
        dados = ler_json(caminho)
    except ValueError as erro:
        return [], {}, str(erro)
    falas = dados.get("falas")
    if dados.get("sha256") != edicao.get("sha256") or not isinstance(falas, list):
        return [], {}, f"{nome} foi congelado de outro vídeo (sha256 diferente do da edição aprovada) ou não traz a lista falas"
    ouvidas = dados.get("soltas") if isinstance(dados.get("soltas"), dict) else {}
    return [f for f in falas if isinstance(f, dict)], {k: v for k, v in ouvidas.items() if isinstance(v, dict)}, None


def problemas_da_edicao(edicao, pasta):
    if not edicao:
        return ["edicao_aprovada: falta a edição aprovada (arquivo, sha256, falas e fonte)"]
    achados = [f"edicao_aprovada: {p}" for p in (problema_da_fonte(edicao, pasta),) if p]
    for campo in ("arquivo", "sha256"):
        if not edicao.get(campo):
            achados.append(f"edicao_aprovada: falta {campo}")
    video = os.path.expanduser(edicao.get("arquivo") or "")
    if video and edicao.get("sha256") and os.path.isfile(video) and sha256_do_arquivo(video) != edicao["sha256"]:
        achados.append(f"edicao_aprovada: {video} mudou depois de aprovada (sha256 diferente do gravado)")
    return achados


def listas_do_arquivo(dados):
    listas, problemas = {}, []
    for lista in LISTAS:
        valor = dados.get(lista) or []
        if not isinstance(valor, list) or not all(isinstance(e, dict) for e in valor):
            problemas.append(f"{lista}/: precisa ser uma lista de objetos")
            valor = [e for e in valor if isinstance(e, dict)] if isinstance(valor, list) else []
        listas[lista] = valor
    return listas, problemas


def ler(caminho):
    dados = ler_json(caminho)
    pasta = os.path.dirname(os.path.abspath(caminho))
    listas, malformadas = listas_do_arquivo(dados)
    edicao = dados.get("edicao_aprovada") if isinstance(dados.get("edicao_aprovada"), dict) else {}
    falas, ouvidas, sem_falas = carregar_falas(edicao, pasta)
    problemas = malformadas + problemas_da_edicao(edicao, pasta)
    problemas += [f"edicao_aprovada: {sem_falas}"] if sem_falas else []
    for lista in LISTAS:
        problemas += problemas_da_lista(lista, listas[lista], pasta)
    problemas += problemas_das_soltas(listas["soltas"])
    problemas += problemas_dos_alvos(listas["remocoes"], ids_por_lista(listas, falas), bool(falas))
    return Aprovado(caminho, edicao, listas["soltas"], listas["animacoes"], listas["visuais"], listas["remocoes"], falas, problemas, ouvidas)
