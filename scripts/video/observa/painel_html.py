from html import escape

from scripts.video.observa import painel_svg
from scripts.video.observa.painel_svg import numero_br
from scripts.video.observa.sessoes import ETAPAS

CABECA = (
    '<!doctype html>\n<html lang="pt-BR" data-theme="luxury">\n<head>\n<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n<title>Painel do vídeo: custo, tokens e tempo</title>\n'
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/daisyui@5.5.19/daisyui.css">\n'
    '<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/daisyui@5.5.19/themes.css">\n'
    '<script src="https://cdn.jsdelivr.net/npm/@tailwindcss/browser@4.2.4/dist/index.global.js"></script>\n'
    '<style>*,*::before,*::after{box-sizing:border-box}:where(.grid,.flex)>*{min-width:0}'
    ':where(p,h1,h2,h3,li,td,th,.badge){overflow-wrap:anywhere}:where(img,svg){max-width:100%;height:auto}'
    'body{background:var(--color-base-100);color:var(--color-base-content)}</style>\n</head>\n'
)
METRICAS = (
    ("custo_usd", "Custo estimado (US$)", 2), ("tokens", "Tokens", 0), ("horas_ia", "Horas de IA", 2),
    ("horas_dono", "Horas do dono", 2), ("cota_pct", "Cota de 7 dias (%, est.)", 1), ("comentarios", "Comentários do dono", 0), ("travas", "Travas novas", 0),
)
SEM_REGISTRO = ("cota_pct", "horas_dono")
METAS = (("custo_por_min", "Custo por minuto pronto"), ("horas_por_min", "Horas por minuto pronto"), ("comentarios", "Comentários do dono"))


def seta_da_variacao(valor):
    if valor is None:
        return '<span class="badge badge-ghost">sem comparação</span>'
    if valor == 0:
        return '<span class="badge badge-ghost">igual</span>'
    palavra, classe = ("▼ caiu", "badge-success") if valor < 0 else ("▲ subiu", "badge-warning")
    return f'<span class="badge badge-soft {classe}">{palavra} {numero_br(abs(valor), 1)}%</span>'


def cartoes(numero, parte, comparacao):
    itens = []
    for campo, titulo, casas in METRICAS:
        valor = parte["total"][campo]
        texto = "—" if campo in SEM_REGISTRO and not valor else numero_br(valor, casas)
        extra = f"≈ R$ {numero_br(parte['total']['custo_brl'])}" if campo == "custo_usd" else ""
        itens.append(
            f'<div class="rounded-box bg-base-200 p-4"><div class="text-sm opacity-80">{titulo}</div><div class="text-xl sm:text-3xl font-bold">{texto}</div>'
            f'<div class="text-xs mt-1 flex flex-wrap items-center gap-1">{escape(extra)} {seta_da_variacao(comparacao.get(campo)) if comparacao else ""}</div></div>')
    return f'<div class="grid grid-cols-2 gap-3 lg:grid-cols-4" id="parte-{numero}-numeros">{"".join(itens)}</div>'


def metas(comparacao):
    if not comparacao:
        return '<p class="opacity-80">Só há uma parte com dados: a comparação começa na parte seguinte.</p>'
    linhas = []
    for campo, titulo in METAS:
        valor = comparacao.get(campo)
        estado = "sem dado" if valor is None else ("caindo" if valor < 0 else ("estável" if valor == 0 else "subindo"))
        classe = {"caindo": "badge-success", "subindo": "badge-error"}.get(estado, "badge-ghost")
        linhas.append(f'<tr><td>{titulo}</td><td><span class="badge {classe}">{estado}</span></td><td>{seta_da_variacao(valor)}</td></tr>')
    return ('<div class="overflow-x-auto rounded-box border border-base-content/10"><table class="table" id="metas"><thead><tr>'
            '<th>Meta</th><th>Estado</th><th>Contra a parte anterior</th></tr></thead><tbody>' + "".join(linhas) + "</tbody></table></div>")


def tabela_de_partes(agregado):
    numeros = sorted(agregado)
    cabeca = "".join(f"<th>Parte {n}</th>" for n in numeros)
    linhas = []
    for campo, titulo, casas in METRICAS:
        celulas = "".join(f"<td>{numero_br(agregado[n]['total'][campo], casas)}</td>" for n in numeros)
        linhas.append(f"<tr><td>{titulo}</td>{celulas}</tr>")
    for chave, titulo, casas in (("custo_usd", "Custo por minuto pronto (US$)", 3), ("horas", "Horas por minuto pronto", 2)):
        celulas = "".join(
            "<td>" + ("sem dado" if agregado[n]["por_minuto"][chave] is None else numero_br(agregado[n]["por_minuto"][chave], casas)) + "</td>"
            for n in numeros)
        linhas.append(f"<tr><td>{titulo}</td>{celulas}</tr>")
    return (f'<div class="overflow-x-auto rounded-box border border-base-content/10"><table class="table table-zebra" id="partes"><thead><tr><th>Medida</th>{cabeca}'
            f'</tr></thead><tbody>{"".join(linhas)}</tbody></table></div>')


def ordem_das_etapas(etapas):
    return [e for e in ETAPAS if e in etapas] + sorted(e for e in etapas if e not in ETAPAS)


def tabela_de_etapas(numero, parte):
    linhas = []
    for nome in ordem_das_etapas(parte["etapas"]):
        e = parte["etapas"][nome]
        linhas.append(
            f"<tr><td>{escape(nome)}</td><td>{e['sessoes']}</td><td>{numero_br(e['tokens'], 0)}</td><td>{numero_br(e['horas_ia'])}</td>"
            f"<td>{numero_br(e['horas_dono']) if e['horas_dono'] else '—'}</td><td>{numero_br(e['custo_usd'])} (R$ {numero_br(e['custo_brl'])})</td>"
            f"<td>{numero_br(e['cota_pct'], 1) + '%' if e['cota_pct'] else '—'}</td><td>{e['comentarios']}</td><td>{e['travas']}</td></tr>")
    return (f'<div class="overflow-x-auto rounded-box border border-base-content/10"><table class="table table-zebra whitespace-nowrap" id="parte-{numero}-etapas"><thead><tr>'
            "<th>Etapa</th><th>Sessões</th><th>Tokens</th><th>Horas de IA</th><th>Horas do dono</th><th>US$ e R$ (est.)</th>"
            f"<th>Cota 7 dias (est.)</th><th>Comentários</th><th>Travas</th></tr></thead><tbody>{''.join(linhas)}</tbody></table></div>")


def graficos(numero, parte):
    nomes = ordem_das_etapas(parte["etapas"])
    custo = [(n, parte["etapas"][n]["custo_usd"]) for n in nomes]
    horas = [(n, parte["etapas"][n]["horas_ia"] + parte["etapas"][n]["horas_dono"]) for n in nomes]
    return (f'<div class="grid gap-8"><div><h4 class="font-bold mb-2">Custo estimado por etapa (US$)</h4>'
            f'{painel_svg.barras(f"custo-p{numero}", f"Custo por etapa, parte {numero}", custo, lambda v: numero_br(v))}</div>'
            f'<div><h4 class="font-bold mb-2">Horas por etapa (IA e dono)</h4>'
            f'{painel_svg.barras(f"horas-p{numero}", f"Horas por etapa, parte {numero}", horas, lambda v: numero_br(v) + " h")}</div></div>')


def bloco_da_parte(numero, agregado, comparacoes):
    parte = agregado[numero]
    minutos = parte["minutos_prontos"]
    pronto = f"{numero_br(minutos)} min de vídeo pronto" if minutos else "duração do vídeo pronto ainda sem registro (linha versao com duracao_s)"
    return (f'<section id="parte-{numero}" class="mt-12"><h2 class="text-2xl font-bold mb-1">Parte {numero}</h2>'
            f'<p class="opacity-80 mb-4">{pronto}.</p>{cartoes(numero, parte, comparacoes.get(numero))}'
            f'<div class="mt-6">{tabela_de_etapas(numero, parte)}</div><div class="mt-6">{graficos(numero, parte)}</div></section>')


def lista(titulo, nomes, vazio):
    if not nomes:
        return f'<div class="alert alert-success"><span>{vazio}</span></div>'
    itens = "".join(f"<li><code>{escape(n)}</code></li>" for n in nomes)
    return f'<div class="alert alert-warning alert-vertical"><span class="font-bold">{titulo}</span><ul class="list-disc pl-6">{itens}</ul></div>'


def bloco_de_fora(fora, tabela):
    f = fora["ferramenta"]
    modelos = "".join(
        f"<tr><td><code>{escape(nome)}</code></td><td>"
        + ("desconhecido: sem número" if preco is None else ("igual a " + escape(preco["igual_a"]) if "igual_a" in preco
                                                              else f"entrada US$ {numero_br(preco['entrada'])} · saída US$ {numero_br(preco['saida'])} por milhão"))
        + "</td></tr>" for nome, preco in tabela["modelos"].items())
    return (
        '<section id="fora" class="mt-12"><h2 class="text-2xl font-bold mb-2">Fora das partes</h2>'
        '<p class="opacity-80 mb-4">Workers que construíram a ferramenta (travas, revisões, consertos). Não pertencem a uma parte do vídeo, mas custam.</p>'
        f'<div class="stats stats-vertical lg:stats-horizontal shadow w-full" id="fora-numeros"><div class="stat"><div class="stat-title">Sessões</div>'
        f'<div class="stat-value text-3xl">{f["sessoes"]}</div></div><div class="stat"><div class="stat-title">Tokens</div>'
        f'<div class="stat-value text-3xl">{numero_br(f["tokens"], 0)}</div></div><div class="stat"><div class="stat-title">Horas de IA</div>'
        f'<div class="stat-value text-3xl">{numero_br(f["horas"])}</div></div><div class="stat"><div class="stat-title">Custo estimado (US$)</div>'
        f'<div class="stat-value text-3xl">{numero_br(f["custo_usd"])}</div><div class="stat-desc">≈ R$ {numero_br(f["custo_brl"])}</div></div></div>'
        f'<div class="mt-6 grid gap-4">{lista("Workers de vídeo sem etapa e parte (entram em atribuicoes.json)", fora["sem_atribuicao"], "Todo worker de vídeo tem etapa e parte.")}'
        f'{lista("Workers atribuídos a uma parte, sem medida no metricas.jsonl (sessão aberta ou ainda não recolhida)", fora["sem_medida"], "Todo worker atribuído tem medida.")}</div></section>'
        '<section id="estimativa" class="mt-12"><h2 class="text-2xl font-bold mb-2">Como ler o custo</h2>'
        f'<div class="alert alert-info alert-vertical"><span>{escape(tabela["aviso"])}.</span>'
        f'<span>Dólar a R$ {numero_br(tabela["cambio_brl"])}. Cache lido a {numero_br(tabela["cache_lido"] * 100, 0)}% e cache escrito a '
        f'{numero_br(tabela["cache_escrito"] * 100, 0)}% do preço de entrada.</span></div>'
        f'<div class="overflow-x-auto rounded-box border border-base-content/10 mt-4"><table class="table" id="precos"><thead><tr><th>Modelo</th><th>Preço de lista</th></tr></thead>'
        f"<tbody>{modelos}</tbody></table></div></section>")


def pagina(agregado, comparacoes, fora, rodape):
    tabela, gerado = rodape
    numeros = sorted(agregado)
    ultima = numeros[-1] if numeros else None
    abertura = ("Quanto custa e quanto demora cada parte do vídeo"
                if ultima else "Ainda não há parte com sessões registradas")
    corpo = [
        f'<main class="mx-auto max-w-6xl p-6 lg:p-10"><header><h1 class="text-4xl font-bold">{abertura}</h1>'
        '<p class="mt-2 text-lg opacity-80">Dinheiro, tokens e horas por etapa, parte contra parte. A meta: o custo e o tempo por minuto pronto caem, e os comentários do dono também.</p>'
        f'<p class="mt-1 text-sm opacity-60">Gerado em {escape(gerado)}. Valores em dólar e real são estimativas de preço de lista; a conta real é a assinatura.</p></header>']
    if ultima is not None:
        corpo.append(f'<section id="metas-da-parte" class="mt-8"><h2 class="text-2xl font-bold mb-3">A meta, na parte {ultima}</h2>{metas(comparacoes.get(ultima))}</section>')
        corpo.append(f'<section id="comparacao" class="mt-12"><h2 class="text-2xl font-bold mb-3">Parte contra parte</h2>{tabela_de_partes(agregado)}</section>')
    corpo.append(f'<section id="origem" class="mt-12"><h2 class="text-2xl font-bold mb-3">De onde vêm os números</h2>{painel_svg.diagrama()}</section>')
    corpo += [bloco_da_parte(n, agregado, comparacoes) for n in numeros]
    corpo.append(bloco_de_fora(fora, tabela))
    corpo.append("</main>")
    return CABECA + "<body>\n" + "\n".join(corpo) + "\n</body>\n</html>\n"
