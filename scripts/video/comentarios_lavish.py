import json
import re

CABECALHO = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:]+[+-]\d\d:\d\d) rc=", re.M)
LISTA = re.compile(r"^prompts\[(\d+)\]:\s*$", re.M)
TABELA = re.compile(r"^prompts\[(\d+)\]\{([^}]*)\}:\s*$", re.M)
ARQUIVO = re.compile(r"^  file: (.+)$", re.M)
CAMPO = re.compile(r"^    ([a-z]+): ?(.*)$")
ITEM = re.compile(r"^  - ([a-z]+): ?(.*)$")
CAMPOS = ("uid", "prompt", "selector", "tag", "text")


class ErroDeSessao(Exception):
    pass


def valor(bruto):
    bruto = bruto.strip()
    if bruto.startswith('"'):
        try:
            return json.loads(bruto)
        except json.JSONDecodeError as erro:
            raise ErroDeSessao(f"texto entre aspas que não fecha: {bruto[:60]!r}") from erro
    return bruto


def pedacos_da_linha(linha):
    pedacos, i = [], 0
    while i <= len(linha):
        if linha[i:i + 1] == '"':
            fim = i + 1
            while fim < len(linha) and linha[fim] != '"':
                fim += 2 if linha[fim] == "\\" else 1
            pedacos.append(valor(linha[i:fim + 1]))
            i = fim + 2
        else:
            fim = linha.find(",", i)
            fim = len(linha) if fim < 0 else fim
            pedacos.append(linha[i:fim].strip())
            i = fim + 1
    return pedacos


def da_lista(linhas):
    itens = []
    for linha in linhas:
        if linha.startswith("  - "):
            achou = ITEM.match(linha)
            itens.append({achou.group(1): valor(achou.group(2))} if achou else {})
        elif itens and (achou := CAMPO.match(linha)) and achou.group(1) in CAMPOS:
            itens[-1][achou.group(1)] = valor(achou.group(2))
        elif linha and not linha.startswith("    "):
            break
    return itens


def da_tabela(linhas, nomes):
    itens = []
    for linha in linhas:
        if not linha.startswith("  "):
            break
        pedacos = pedacos_da_linha(linha.strip())
        itens.append(dict(zip(nomes, pedacos)))
    return itens


def itens_do_bloco(bloco):
    linhas = bloco.splitlines()
    for numero, linha in enumerate(linhas):
        if LISTA.match(linha):
            return da_lista(linhas[numero + 1:])
        tabela = TABELA.match(linha)
        if tabela:
            return da_tabela(linhas[numero + 1:], tabela.group(2).split(","))
    return []


def blocos(texto):
    marcas = list(CABECALHO.finditer(texto))
    for indice, marca in enumerate(marcas):
        fim = marcas[indice + 1].start() if indice + 1 < len(marcas) else len(texto)
        yield marca.group(1), texto[marca.end():fim]


def ler_sessao(texto):
    achados, pagina = [], None
    for hora, bloco in blocos(texto):
        arquivo = ARQUIVO.search(bloco)
        pagina = arquivo.group(1).strip() if arquivo else pagina
        for item in itens_do_bloco(bloco):
            achados.append({**{c: item.get(c, "") for c in CAMPOS}, "hora": hora})
    if not achados:
        raise ErroDeSessao("a sessão não tem nenhum comentário (bloco prompts[N] com a resposta do dono)")
    return pagina, achados
