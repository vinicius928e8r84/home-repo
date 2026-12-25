import re

NADA_FEITO = "nao cliquei; tirei a anotacao"
CAIU_ANTES = "o robô caiu antes de chegar ao seu PC"
LARGUE = "Largue o mouse: o robô começa depois de 1 min parado"
FAZENDO = "Montando no seu PC, costuma levar uns 3 min"
LINK = r"https://x\.com/fromvinicius/status/\d+"
RECUSAS = (
    ("o selo aprovado nao bate", "nao_saiu", "o post mudou depois do seu toque"),
    ("ha PARA", "nao_saiu", "o botão de parar está ligado"),
    ("ja houve uma tentativa", "duvida", "o robô já tentou este post antes"),
    ("ja consta no saiu", "duvida", "consta que este post já saiu"),
    ("o X esta aberto", "nao_saiu", "você abriu o X para postar este à mão"),
    (r"o \S+ tem entrada na fila", "nao_saiu", "este post está na fila da API"),
)
PARADAS = (
    ("PAREI: ele mexeu no PC", "você mexeu no PC enquanto o robô montava"),
    ("PAREI: janelas do alvo", "não achei a janela do X no Opera do seu PC"),
)
VALE_ESPERAR = tuple(frase for _, frase in PARADAS)


def _sem_clique(linhas):
    dito = next((n for n in linhas if n.startswith(("ESPERA:", "PAREI:"))), "")
    if dito.startswith("ESPERA:"):
        return "esperar", "você estava usando o PC", []
    conhecido = next((frase for comeco, frase in PARADAS if dito.startswith(comeco)), "")
    return "nao_saiu", conhecido or f"o robô parou antes de clicar: {dito or 'sem dizer por quê'}", []


def veredito(saida):
    linhas = [n.strip() for n in saida.splitlines() if n.strip()]
    fim = linhas[-1] if linhas else ""
    if fim.startswith("SAIU:"):
        return "saiu", "", re.findall(LINK, fim)
    if "CLIQUE" in linhas:
        return "duvida", "o robô clicou e não conseguiu confirmar", []
    if fim == NADA_FEITO:
        return _sem_clique(linhas)
    sabida = next(((fase, motivo, []) for padrao, fase, motivo in RECUSAS if re.match(padrao, fim)), None)
    return sabida or ("duvida", "o robô não respondeu direito", [])
