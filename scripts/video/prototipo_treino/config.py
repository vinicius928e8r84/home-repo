import os

PASTA = os.environ.get("TREINO_V2_PASTA", os.path.expanduser("~/video-dados/treino-v2"))
WEB = os.path.join(os.path.dirname(__file__), "web")
CENAS = (9, 10, 11, 12)
VOZ = "en-US-AndrewNeural"
VELOCIDADE = "-20%"
PORTA = 4396
TENTATIVAS_DE_SINTESE = 6
FOLGA_DO_TRECHO_S = 0.12
FOLGA_DA_VOZ_S = 0.2
PONTOS_DA_CURVA = 4
QUADROS_MINIMOS_DO_PONTO = 2
PALAVRAS_MAXIMAS_DO_TRECHO = 3
FORTES_POR_FRASE = 2
GRAVACAO_MINIMA_BYTES = 2000
GRAVACAO_MAXIMA_BYTES = 30_000_000
JANELA_CURTA_S = 10
FOLGA_DA_JANELA_S = 2.0

TRECHO_VOZEADO_MINIMO_QUADROS = 6
PONTOS_DO_CONTORNO = 160
RAIO_DO_ALISAMENTO = 3
PALAVRAS_DE_APOIO = frozenset(
    "okay ok so now well then if because let let's it's i'm i'll i've you're that's there's will would can could "
    "should may might must am he she they them their our your his her us what which who when where why how than "
    "just also too very".split()
)


def caminho(*partes):
    return os.path.join(PASTA, *partes)
