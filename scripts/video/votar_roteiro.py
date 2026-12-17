import hashlib
import re

from scripts.video.votar_regras import reprovar

MARCA = 'data-pagina="roteiro"'
SELO = "data-voz-resultado"
ACUSACOES = "data-acusacoes"
SHA = "data-mapa-sha256"
HEX64 = re.compile(r"[0-9a-f]{64}")
COMO_GERAR = "python -m scripts.video.portao <mapa_fala.json> e cole o trecho que ele imprime na página"


def sha256_do_arquivo(caminho):
    resumo = hashlib.sha256()
    with open(caminho, "rb") as arquivo:
        for bloco in iter(lambda: arquivo.read(65536), b""):
            resumo.update(bloco)
    return resumo.hexdigest()


def e_de_roteiro(alvo, exigir):
    return exigir or alvo.contar(MARCA) > 0


def faltas_do_mapa(mapa):
    if not mapa["acusacoes"]:
        return []
    return [reprovar(
        f"o voz acusa {mapa['acusacoes']} problema(s) no mapa de fala {mapa['mapa']}, seja qual for o selo que a página declara",
        "conserte o mapa de fala, rode o portao até sair 0 e só então publique a página",
    )]


def faltas_do_selo(atributos, sha_do_mapa):
    if not atributos:
        return [reprovar(
            f"a página de roteiro não traz o resultado do voz (nenhum elemento com {SELO})",
            f"rode {COMO_GERAR}; o dono só vê o roteiro depois de o voz passar com 0 acusações",
        )]
    faltas = []
    acusacoes = atributos.get(ACUSACOES, "")
    if not re.fullmatch(r"\d+", acusacoes):
        faltas.append(reprovar(f"{ACUSACOES} não é um número: {acusacoes!r}", f"o selo vem do portao: {COMO_GERAR}"))
    elif int(acusacoes) > 0:
        faltas.append(reprovar(
            f"a página declara {acusacoes} acusação(ões) do voz",
            "conserte o mapa de fala, rode o voz de novo até sair 0 e só então publique a página",
        ))
    sha = atributos.get(SHA, "")
    if not HEX64.fullmatch(sha):
        faltas.append(reprovar(f"{SHA} não é um sha256 (64 letras hexadecimais): {sha[:20]!r}", f"o selo vem do portao: {COMO_GERAR}"))
    elif sha != sha_do_mapa:
        faltas.append(reprovar(
            "o sha256 da página não é o do mapa de fala conferido: o mapa mudou depois do voz, ou o selo é de outro mapa",
            "rode o portao de novo no mapa atual e troque o selo da página",
        ))
    return faltas


def faltas_sem_mapa():
    return [reprovar(
        "a página de roteiro foi votada sem o mapa de fala: o selo que ela declara não pode ser conferido",
        "passe --mapa <mapa_fala.json>: o votar roda o voz nesse mapa e exige 0 acusações",
    )]


def faltas(alvo, exigir=False, mapa=None):
    if not e_de_roteiro(alvo, exigir):
        return []
    if mapa is None:
        return faltas_sem_mapa()
    return faltas_do_mapa(mapa) + faltas_do_selo(alvo.atributos_de(SELO), mapa["sha256"])
