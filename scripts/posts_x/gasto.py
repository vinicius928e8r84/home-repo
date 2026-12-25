from datetime import UTC

from scripts.coletor import x_leitura
from scripts.posts_x import texto

TETO_DO_CICLO_USD = 5.0
USD_POR_LEITURA_DO_COLETOR = 0.001
USD_POR_POST = 0.015
USD_POR_POST_COM_LINK = 0.20
USD_POR_IMAGEM = 0.005
USD_POR_POST_LIDO = 0.001
USD_DA_LEITURA = 100 * USD_POR_POST_LIDO


def do_coletor(persona, agora):
    caderno = x_leitura.Caderno(persona)
    ciclo = x_leitura.ciclo_de(agora)
    leituras = max(x_leitura.TETO_DO_CICLO, caderno.dados["liberado"].get(ciclo, 0), caderno.gasto(ciclo))
    return leituras * USD_POR_LEITURA_DO_COLETOR


def resta(estado, persona, agora):
    return TETO_DO_CICLO_USD - do_coletor(persona, agora) - estado["gasto"].get(x_leitura.ciclo_de(agora), 0.0)


def de_uma_parte(parte, com_imagem):
    preco = USD_POR_POST_COM_LINK if texto.tem_link(parte) else USD_POR_POST
    return preco + (USD_POR_IMAGEM if com_imagem else 0)


def cobrar(estado, agora, valor):
    estado["gasto"][x_leitura.ciclo_de(agora)] = round(estado["gasto"].get(x_leitura.ciclo_de(agora), 0.0) + valor, 4)


def cobrar_leitura(estado, agora, lidos):
    dia = agora.astimezone(UTC).date().isoformat()
    cobrados = estado.get("lidos", {}).get(dia, [])
    novos = [numero for numero in lidos if numero not in cobrados]
    estado["lidos"] = {dia: cobrados + novos}
    cobrar(estado, agora, len(novos) * USD_POR_POST_LIDO)
