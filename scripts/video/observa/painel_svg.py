from html import escape

LARGURA = 900
ALTURA_DA_LINHA = 34
RECUO = 190
RESERVA_DO_VALOR = 130


def numero_br(valor, casas=2):
    return f"{valor:,.{casas}f}".replace(",", "#").replace(".", ",").replace("#", ".")


def barras(identificador, titulo, pares, formatar):
    if not pares:
        return f'<p class="opacity-70" id="{escape(identificador)}">Sem dados para este gráfico ainda.</p>'
    maior = max(valor for _, valor in pares) or 1
    espaco = LARGURA - RECUO - RESERVA_DO_VALOR
    altura = ALTURA_DA_LINHA * len(pares) + 12
    corpo = []
    for posicao, (rotulo, valor) in enumerate(pares):
        y = 6 + posicao * ALTURA_DA_LINHA
        largura = max(2, round(espaco * valor / maior))
        corpo.append(
            f'<g id="{escape(identificador)}-{posicao}"><title>{escape(rotulo)}: {escape(formatar(valor))}</title>'
            f'<text x="{RECUO - 12}" y="{y + 19}" text-anchor="end" font-size="17" fill="currentColor">{escape(rotulo)}</text>'
            f'<rect x="{RECUO}" y="{y + 3}" width="{largura}" height="22" rx="4" fill="currentColor" fill-opacity="0.85"/>'
            f'<text x="{RECUO + largura + 10}" y="{y + 19}" font-size="17" fill="currentColor">{escape(formatar(valor))}</text></g>'
        )
    return (f'<svg id="{escape(identificador)}" viewBox="0 0 {LARGURA} {altura}" width="100%" role="img" aria-label="{escape(titulo)}">'
            f'<title>{escape(titulo)}</title>{"".join(corpo)}</svg>')


def caixa(identificador, ponto, titulo, linha):
    (x, y), largura = ponto, 250
    return (f'<g id="{identificador}"><title>{escape(titulo)}: {escape(linha)}</title>'
            f'<rect x="{x}" y="{y}" width="{largura}" height="78" rx="10" style="fill:var(--color-base-200)" stroke="currentColor" stroke-width="1.5"/>'
            f'<text x="{x + largura // 2}" y="{y + 32}" text-anchor="middle" font-size="16" font-weight="700" fill="currentColor">{escape(titulo)}</text>'
            f'<text x="{x + largura // 2}" y="{y + 56}" text-anchor="middle" font-size="13" fill="currentColor" opacity="0.8">{escape(linha)}</text></g>')


def seta(identificador, de, para, rotulo):
    (x1, y1), (x2, y2) = de, para
    return (f'<g id="{identificador}"><title>{escape(rotulo)}</title>'
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="currentColor" stroke-width="2" marker-end="url(#ponta)"/></g>')


def diagrama():
    pecas = [
        caixa("no-metricas", (10, 20), "metricas.jsonl", "tokens e minutos de cada worker"),
        caixa("no-observar", (325, 20), "observar sessoes", "junta, põe etapa, parte e preço"),
        caixa("no-registro", (640, 20), "registro.jsonl", "uma linha de sessão por worker"),
        caixa("no-atribuicoes", (10, 190), "atribuicoes.json", "a etapa e a parte de cada worker"),
        caixa("no-precos", (325, 190), "precos.json", "preço de lista: estimativa"),
        caixa("no-painel", (640, 190), "painel.html", "custo, tokens, horas, comentários"),
        caixa("no-dono", (640, 340), "ações do dono", "linhas do registro, com horário"),
    ]
    setas = [
        seta("seta-1", (262, 59), (323, 59), "os tokens seguem para o passo que monta a linha"),
        seta("seta-2", (577, 59), (638, 59), "cada worker vira uma linha da parte"),
        seta("seta-3", (200, 188), (340, 100), "a atribuição diz a etapa e a parte"),
        seta("seta-4", (450, 188), (450, 100), "o preço vira custo na linha"),
        seta("seta-5", (765, 100), (765, 188), "o painel lê o registro"),
        seta("seta-6", (765, 338), (765, 270), "o horário do dono vira as horas dele"),
    ]
    return ('<svg id="diagrama" viewBox="0 0 900 440" width="100%" role="img" aria-label="De onde vêm os números do painel">'
            '<title>De onde vêm os números do painel</title>'
            '<defs><marker id="ponta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
            '<path d="M0 0 L10 5 L0 10 z" fill="currentColor"/></marker></defs>' + "".join(pecas + setas) + "</svg>")
