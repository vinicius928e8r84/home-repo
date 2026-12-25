import json
import re

ITENS = "data-voto-itens"
OPCAO = "data-voto-opcao"
AVANCAR = "data-voto-avancar"
CONCLUIR = "data-voto-concluir"
RESUMO = "data-voto-resumo"
CELULAR_PX = 390
FOLGA_PX = 8
DOC = "docs/pagina-de-voto.md"


class ErroDeClique(Exception):
    pass


def reprovar(o_que, conserto):
    return f"{o_que}\n    conserto: {conserto} (contrato em {DOC})"


def ler_itens(bruto):
    if bruto is None:
        return [], reprovar(
            f"a página não tem {ITENS}: a trava não sabe quantos itens há para votar",
            f"ponha {ITENS}='[\"id-1\", \"id-2\"]' (um texto por item, o que aparece no resumo) em um elemento da página",
        )
    try:
        itens = json.loads(bruto)
    except json.JSONDecodeError:
        itens = None
    if not isinstance(itens, list) or not itens or not all(isinstance(i, str) and i.strip() for i in itens):
        return [], reprovar(
            f"{ITENS} não é uma lista JSON de textos não vazios: {bruto[:80]!r}",
            f"escreva {ITENS}='[\"id-1\", \"id-2\"]', com um texto por item",
        )
    if len(set(itens)) != len(itens):
        return [], reprovar(f"{ITENS} repete itens", "cada item aparece uma vez só na lista")
    return itens, None


def faltas_do_contrato(alvo):
    faltas = []
    if not alvo.contar(OPCAO):
        faltas.append(reprovar(
            f"nenhum elemento tem {OPCAO}: a trava não acha onde votar",
            f"ponha {OPCAO}=\"valor\" em cada botão (ou opção) que registra um voto",
        ))
    if not alvo.contar(RESUMO):
        faltas.append(reprovar(
            f"nenhum elemento tem {RESUMO}: a página não mostra o resumo para o dono copiar",
            f"ponha {RESUMO} no elemento (caixa de texto ou bloco) com o resumo que o dono copia",
        ))
    return faltas


def contem(texto, termo):
    return re.search(rf"(?<![\w-]){re.escape(termo)}(?![\w-])", texto, re.IGNORECASE)


def itens_que_faltam(texto, itens):
    return [i for i in itens if not contem(texto, i)]


def voto_na_linha(linhas, item, valor):
    return any(contem(linha.replace(item, " "), valor) for linha in linhas if contem(linha, item))


def votos_que_faltam(texto, votos):
    linhas = texto.splitlines()
    return [item for item, valor in votos if not voto_na_linha(linhas, item, valor)]


def conferir_resumo(visivel, texto, votos):
    itens = [item for item, _ in votos]
    if not visivel:
        return [reprovar(
            "depois do último voto, o resumo para copiar não ficou visível",
            f"mostre o elemento {RESUMO} quando o último item for votado (CSS e código têm de concordar: "
            "se o CSS esconde o painel do fim, o código tem de dar a ele um display que o mostre)",
        )]
    if not texto.strip():
        return [reprovar("o resumo ficou visível mas vazio", f"preencha o elemento {RESUMO} com um item por linha")]
    faltam = itens_que_faltam(texto, itens)
    if faltam:
        return [reprovar(
            f"o resumo não lista {len(faltam)} de {len(itens)} itens: {', '.join(faltam[:6])}",
            f"liste todos os itens de {ITENS} no resumo, mesmo os sem voto",
        )]
    erradas = votos_que_faltam(texto, votos)
    if erradas:
        return [reprovar(
            f"o resumo não mostra o voto dado em {len(erradas)} de {len(itens)} itens: {', '.join(erradas[:6])}",
            f"escreva na linha de cada item o valor do {OPCAO} votado; se o voto não avançou o item, o clique não valeu",
        )]
    return []


def faltas_no_celular(tela, erros):
    culpado = f" (o que vai mais à direita: {tela['culpado']})" if tela["culpado"] else ""
    casos = (
        (tela["largura"] > CELULAR_PX, f"a página é montada com {tela['largura']} px e encolhida, com a letra miúda",
         'ponha <meta name="viewport" content="width=device-width, initial-scale=1"> no <head>'),
        (tela["sobra"] > FOLGA_PX, f"a página sobra {tela['sobra']} px para o lado{culpado}", "deixe a tabela ou o bloco largo rolar dentro dele (overflow-x: auto) ou quebrar a linha"),
        (tela["cortado"], f"{tela['cortado']} é cortado na borda e não há como rolar até o resto", "tire o overflow hidden ou a altura fixa, ou deixe o bloco rolar (overflow: auto) ou quebrar a linha"),
        (tela["escondidas"] > 0, f"somem opções de voto que aparecem no computador: {tela['escondidas']}", f"mostre todas as opções {OPCAO} também em tela estreita"),
        (erros, f"o código da página deu erro ao abrir: {''.join(erros[:1])}", "abra a página com o console aberto e corrija o erro"),
    )
    return [reprovar(f"no celular ({CELULAR_PX} px) {o_que}", conserto) for falhou, o_que, conserto in casos if falhou]


def resumo_antes_do_fim(alvo):
    visivel, texto = alvo.resumo_agora()
    if visivel and texto.strip():
        return reprovar(
            "o resumo já está visível e preenchido antes do último voto",
            f"o elemento {RESUMO} só aparece depois do último item votado; um resumo sempre à mostra esconde a página que travou no meio",
        )
    return None


def votar_no_item(alvo, indice):
    prontas = alvo.opcoes_prontas()
    if not prontas:
        return None, reprovar(
            f"no item {indice + 1} nenhuma opção {OPCAO} ficou visível e habilitada",
            "confira se o passo anterior avançou e se o botão não ficou desabilitado ou escondido",
        )
    try:
        valor = alvo.votar(indice % prontas)
    except ErroDeClique as erro:
        return None, reprovar(f"no item {indice + 1} o clique no voto falhou: {erro}", "o botão precisa estar visível e livre de sobreposição")
    alvo.clicar_se_pronto(AVANCAR)
    return valor, None


def percorrer(alvo):
    itens, erro = ler_itens(alvo.itens_bruto())
    faltas = ([erro] if erro else []) + faltas_do_contrato(alvo)
    if faltas:
        return {"itens": len(itens), "votos": 0, "problemas": faltas}
    votos = []
    for indice, item in enumerate(itens):
        ultimo_de_varios = indice == len(itens) - 1 and indice > 0
        problema = resumo_antes_do_fim(alvo) if ultimo_de_varios else None
        valor, problema = (None, problema) if problema else votar_no_item(alvo, indice)
        if problema:
            return {"itens": len(itens), "votos": len(votos), "problemas": [problema]}
        votos.append((item, valor))
    alvo.clicar_se_pronto(CONCLUIR)
    visivel, texto = alvo.resumo()
    return {"itens": len(itens), "votos": len(votos), "problemas": conferir_resumo(visivel, texto, votos)}
