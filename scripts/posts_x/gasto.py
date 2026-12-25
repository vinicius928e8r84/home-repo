from scripts.coletor import x_leitura
from scripts.posts_x import texto

TETO_DO_CICLO_USD = 5.0
USD_POR_LEITURA_DO_COLETOR = 0.001
USD_POR_POST = 0.015
USD_POR_POST_COM_LINK = 0.20
USD_POR_IMAGEM = 0.005


def _mes(agora):
    return f"{agora:%Y-%m}"


def do_coletor(persona, mes):
    caderno = x_leitura.Caderno(persona)
    leituras = max(x_leitura.TETO_DO_MES, caderno.dados["liberado"].get(mes, 0), caderno.gasto(mes))
    return leituras * USD_POR_LEITURA_DO_COLETOR


def resta(estado, persona, agora):
    return TETO_DO_CICLO_USD - do_coletor(persona, _mes(agora)) - estado["gasto"].get(_mes(agora), 0.0)


def de_uma_parte(parte, com_imagem):
    preco = USD_POR_POST_COM_LINK if texto.tem_link(parte) else USD_POR_POST
    return preco + (USD_POR_IMAGEM if com_imagem else 0)


def cobrar(estado, agora, valor):
    estado["gasto"][_mes(agora)] = round(estado["gasto"].get(_mes(agora), 0.0) + valor, 4)
