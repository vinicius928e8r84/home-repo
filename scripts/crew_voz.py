import re

Fail = None
crew = None

PEDIDOS_QUE_ESCREVEM_COM_A_VOZ = re.compile(r"(?<![a-z0-9])(roteiro|mapa-de-fala|treino)(?![a-z0-9])")
NOME_DA_VOZ = "voz/perfil.md"
ARQUIVO_DA_VOZ = "pessoal/" + NOME_DA_VOZ


def escreve_com_a_voz(nome, tipo):
    return bool(PEDIDOS_QUE_ESCREVEM_COM_A_VOZ.search(("%s %s" % (nome or "", tipo or "")).lower()))


def cita_a_voz(pedido, contexto, arquivo):
    return any(ARQUIVO_DA_VOZ in texto or arquivo.as_posix() in texto for texto in [pedido or "", *(contexto or [])])


def recusar_sem_a_voz(nome, tipo, pedido, contexto):
    if not escreve_com_a_voz(nome, tipo):
        return
    pessoal = crew.module("pessoal")
    try:
        arquivo = pessoal.caminho(NOME_DA_VOZ)
    except pessoal.Falta as erro:
        raise Fail("voz", "o pedido de %r escreve fala do dono: %s" % (nome, erro)) from erro
    if not cita_a_voz(pedido, contexto, arquivo):
        raise Fail("voz", "o pedido de %r escreve fala do dono e não cita %s: ponha o arquivo no brief (ou em --context) para o worker ler o perfil de voz antes de escrever (docs/video/processo.md, etapa 2)" % (nome, arquivo.as_posix()))
