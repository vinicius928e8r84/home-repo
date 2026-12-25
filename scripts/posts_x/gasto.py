from datetime import UTC, date, timedelta

from scripts.coletor import x_leitura
from scripts.posts_x import texto

TETO_DO_CICLO_USD = 5.0
USD_POR_LEITURA_DO_COLETOR = 0.001
USD_POR_POST = 0.015
USD_POR_POST_COM_LINK = 0.20
USD_POR_IMAGEM = 0.005
USD_POR_POST_LIDO = 0.001
USD_DA_LEITURA = 100 * USD_POR_POST_LIDO
DIA_QUE_O_CICLO_VIRA = 20


def ciclo(agora):
    dia = agora.astimezone(UTC).date()
    if dia.day < DIA_QUE_O_CICLO_VIRA:
        dia = dia.replace(day=1) - timedelta(days=1)
    return dia.replace(day=DIA_QUE_O_CICLO_VIRA).isoformat()


def do_coletor(persona, agora):
    caderno = x_leitura.Caderno(persona)
    inicio = date.fromisoformat(ciclo(agora))
    meses = [f"{dia:%Y-%m}" for dia in (inicio, inicio + timedelta(days=15))]
    liberados = [caderno.dados["liberado"].get(mes, 0) for mes in meses]
    leituras = max(x_leitura.TETO_DO_MES, *liberados, sum(map(caderno.gasto, meses)))
    return leituras * USD_POR_LEITURA_DO_COLETOR


def resta(estado, persona, agora):
    return TETO_DO_CICLO_USD - do_coletor(persona, agora) - estado["gasto"].get(ciclo(agora), 0.0)


def de_uma_parte(parte, com_imagem):
    preco = USD_POR_POST_COM_LINK if texto.tem_link(parte) else USD_POR_POST
    return preco + (USD_POR_IMAGEM if com_imagem else 0)


def cobrar(estado, agora, valor):
    estado["gasto"][ciclo(agora)] = round(estado["gasto"].get(ciclo(agora), 0.0) + valor, 4)


def cobrar_leitura(estado, agora, lidos):
    dia = agora.astimezone(UTC).date().isoformat()
    cobrados = estado.get("lidos", {}).get(dia, [])
    novos = [numero for numero in lidos if numero not in cobrados]
    estado["lidos"] = {dia: cobrados + novos}
    cobrar(estado, agora, len(novos) * USD_POR_POST_LIDO)
