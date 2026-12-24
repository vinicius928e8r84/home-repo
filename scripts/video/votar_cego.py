import html
import json
import os
import re

from scripts.video.votar_regras import OPCAO, contem, reprovar

CONCORRENTES = "data-voto-concorrentes"
SO_LETRA = re.compile(r"(?:(?:vers[ãa]o|op[çc][ãa]o|lado|roteiro)\s+)?([a-z]|\d{1,2})", re.IGNORECASE)


def ler_lista(bruto):
    try:
        nomes = json.loads(bruto)
    except json.JSONDecodeError:
        return None
    if not isinstance(nomes, list) or not all(isinstance(n, str) and n.strip() for n in nomes):
        return None
    return nomes if len(set(nomes)) == len(nomes) > 1 else None


def ler_gabarito(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        try:
            dados = json.load(arquivo)
        except json.JSONDecodeError:
            return None
    itens = list(dados.values()) if isinstance(dados, dict) else []
    if not itens or not all(isinstance(i, dict) and i and all(isinstance(n, str) for n in i.values()) for i in itens):
        return None
    return dados


def faltas_da_lista(alvo, nomes):
    visivel, texto = alvo.visivel_e_texto(CONCORRENTES)
    calados = [n for n in nomes if n not in texto] if visivel else nomes
    if not calados:
        return []
    return [reprovar(
        f"o dono não lê na página quem concorre: {', '.join(calados)}",
        f"escreva os nomes no texto do elemento com {CONCORRENTES}, à vista antes do primeiro voto, sem dizer qual é qual",
    )]


def faltas_do_gabarito(nomes, itens):
    no_gabarito = set().union(*(versoes.values() for versoes in itens.values()))
    fora, a_mais = sorted(set(nomes) - no_gabarito), sorted(no_gabarito - set(nomes))
    faltas = []
    if fora:
        faltas.append(reprovar(f"concorrente combinado que não está no gabarito: {', '.join(fora)}", "ponha a versão dele na página, ou combine com o dono que ele fica de fora e tire o nome da lista"))
    if a_mais:
        faltas.append(reprovar(f"o gabarito tem quem a página não declara: {', '.join(a_mais)}", f"ponha o nome em {CONCORRENTES} e no texto, com a mesma grafia do gabarito"))
    return faltas


def faltas_do_cego(alvo, nomes, gabarito):
    faltas = faltas_da_lista(alvo, nomes)
    if gabarito is None:
        return faltas + [reprovar("teste cego votado sem o gabarito: não dá para conferir quem concorre", "passe --gabarito <arquivo.json>, no formato {\"item\": {\"A\": \"nome\"}}")]
    itens = ler_gabarito(gabarito)
    if itens is None:
        return faltas + [reprovar(f"não entendi o gabarito {gabarito}", "use o formato {\"item\": {\"A\": \"nome\", \"B\": \"nome\"}}")]
    return faltas + faltas_do_gabarito(nomes, itens)


def letra(valor):
    achado = SO_LETRA.fullmatch(valor.strip())
    return achado[1].upper() if achado else valor.strip()


def faltas_dos_itens(itens, chave):
    sem_chave, sem_pagina = [i for i in itens if i not in chave], [i for i in chave if i not in itens]
    if not sem_chave and not sem_pagina:
        return []
    return [reprovar(
        f"os itens do gabarito não são os da página: faltam no gabarito [{', '.join(sem_chave)}], a página não tem [{', '.join(sem_pagina)}]",
        "use no gabarito os mesmos textos de data-voto-itens, todos e só eles",
    )]


def faltas_das_letras(item, versoes, botoes):
    pedidas = {letra(v) for v in versoes}
    sem_botao = sorted(pedidas - {letra(valor) for valor, _ in botoes})
    sem_dono = sorted({letra(valor) for valor, _ in botoes if SO_LETRA.fullmatch(valor.strip())} - pedidas)
    repetidos = sorted({n for n in versoes.values() if list(versoes.values()).count(n) > 1})
    faltas = []
    if sem_botao:
        faltas.append(reprovar(f"no item {item} o gabarito tem {', '.join(sem_botao)} e a página não oferece", f"ponha o botão da versão, com o {OPCAO} igual à letra do gabarito"))
    if sem_dono:
        faltas.append(reprovar(f"no item {item} a página oferece {', '.join(sem_dono)} e o gabarito não diz de quem é", "ponha no gabarito todas as letras oferecidas no item"))
    if repetidos:
        faltas.append(reprovar(f"no item {item} o gabarito repete {', '.join(repetidos)}", "cada versão do item é de um concorrente diferente"))
    return faltas


def entrega(nome, letra_dele, tela):
    par = rf"""(?<![\w-])["']?{re.escape(letra_dele)}["']?\s*[:=]\s*["']?(?i:{re.escape(nome)})(?![\w-])"""
    return any(contem(html.unescape(botao), nome) for _, botao in tela["botoes"]) or re.search(par, html.unescape(tela["texto"]))


def faltas_de_entrega(chave, telas):
    pares = {(nome, l) for versoes in chave.values() for l, nome in versoes.items()}
    nomes = sorted({nome for nome, l in pares if any(entrega(nome, l, tela) for tela in telas)})
    if not nomes:
        return []
    return [reprovar(
        f"a página entrega quem é quem ({', '.join(nomes)}): o nome está no botão de voto, ou ao lado da letra no texto ou no código",
        "tire da página tudo o que liga a letra ao nome; só o gabarito, fora dela, sabe",
    )]


def faltas_das_versoes(gabarito, itens, telas, votos):
    chave = ler_gabarito(gabarito)
    if chave is None or not itens:
        return []
    faltas = faltas_dos_itens(itens, chave)
    for item, tela in zip(itens, telas, strict=votos == len(itens)):
        if item in chave:
            faltas += faltas_das_letras(item, chave[item], tela["botoes"])
    return faltas + faltas_de_entrega(chave, telas)


def faltas_da_pasta(origem, gabarito):
    if not gabarito or not os.path.exists(origem):
        return []
    pasta = origem if os.path.isdir(origem) else os.path.dirname(os.path.abspath(origem))
    if not any(resolver(gabarito).startswith(resolver(pasta) + os.sep) for resolver in (os.path.abspath, os.path.realpath)):
        return []
    return [reprovar(f"o gabarito está na pasta da página, que é servida ao dono: {gabarito}", "mova o gabarito para fora dela e apague as cópias de dentro")]


def aviso_de_letras(alvo):
    letras = {v for v in alvo.valores(OPCAO) if SO_LETRA.fullmatch(v.strip())}
    if len(letras) < 2:
        return []
    return [f"as opções são só letras ({', '.join(sorted(letras))}): se o dono vota sem saber quem fez cada uma, declare {CONCORRENTES} e passe --gabarito"]


def conferir(alvo, gabarito=None):
    atributos = alvo.atributos_de(CONCORRENTES)
    if atributos is None and gabarito is None:
        return [], aviso_de_letras(alvo)
    nomes = ler_lista((atributos or {}).get(CONCORRENTES, ""))
    if nomes is None:
        return [reprovar(
            f"teste cego sem a lista de quem concorre: falta {CONCORRENTES}, ou ele não é uma lista JSON de dois ou mais nomes distintos",
            f"ponha {CONCORRENTES}='[\"Opus 5.6\", \"Neon\"]' no parágrafo que diz ao dono quem concorre",
        )], []
    return faltas_do_cego(alvo, nomes, gabarito), [f"teste cego com {', '.join(nomes)}. Diga estes nomes ao dono no aviso, sem dizer qual é qual"]
