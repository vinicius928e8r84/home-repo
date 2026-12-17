import re

Fail = None

PEDIDOS_QUE_ESCREVEM_COM_A_VOZ = re.compile(r"(?<![a-z0-9])(roteiro|mapa-de-fala|treino)(?![a-z0-9])")
ARQUIVO_DA_VOZ = "conteudo/voz-vinicius.md"


def escreve_com_a_voz(nome, tipo):
    return bool(PEDIDOS_QUE_ESCREVEM_COM_A_VOZ.search(("%s %s" % (nome or "", tipo or "")).lower()))


def cita_a_voz(pedido, contexto):
    return any(ARQUIVO_DA_VOZ in texto for texto in [pedido or "", *(contexto or [])])


def recusar_sem_a_voz(nome, tipo, pedido, contexto):
    if escreve_com_a_voz(nome, tipo) and not cita_a_voz(pedido, contexto):
        raise Fail("voz", "o pedido de %r escreve fala do dono e não cita %s: ponha o arquivo no brief (ou em --context) para o worker ler o perfil de voz antes de escrever (docs/video/processo.md, etapa 2)" % (nome, ARQUIVO_DA_VOZ))
