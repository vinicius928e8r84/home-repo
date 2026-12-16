import json
import re

ITENS = "data-voto-itens"
OPCAO = "data-voto-opcao"
AVANCAR = "data-voto-avancar"
CONCLUIR = "data-voto-concluir"
RESUMO = "data-voto-resumo"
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


def itens_que_faltam(texto, itens):
    achados = (re.search(rf"(?<![\w-]){re.escape(i)}(?![\w-])", texto, re.IGNORECASE) for i in itens)
    return [i for i, achado in zip(itens, achados) if not achado]


def conferir_resumo(visivel, texto, itens):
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
    return []


def votar_no_item(alvo, indice):
    prontas = alvo.opcoes_prontas()
    if not prontas:
        return reprovar(
            f"no item {indice + 1} nenhuma opção {OPCAO} ficou visível e habilitada",
            "confira se o passo anterior avançou e se o botão não ficou desabilitado ou escondido",
        )
    try:
        alvo.votar(indice % prontas)
    except ErroDeClique as erro:
        return reprovar(f"no item {indice + 1} o clique no voto falhou: {erro}", "o botão precisa estar visível e livre de sobreposição")
    alvo.clicar_se_pronto(AVANCAR)
    return None


def percorrer(alvo):
    itens, erro = ler_itens(alvo.itens_bruto())
    faltas = ([erro] if erro else []) + faltas_do_contrato(alvo)
    if faltas:
        return {"itens": len(itens), "votos": 0, "problemas": faltas}
    for indice in range(len(itens)):
        problema = votar_no_item(alvo, indice)
        if problema:
            return {"itens": len(itens), "votos": indice, "problemas": [problema]}
    alvo.clicar_se_pronto(CONCLUIR)
    visivel, texto = alvo.resumo()
    return {"itens": len(itens), "votos": len(itens), "problemas": conferir_resumo(visivel, texto, itens)}
