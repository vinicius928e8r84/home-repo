import json
import re

from scripts.video.votar_regras import OPCAO, reprovar

CONCORRENTES = "data-voto-concorrentes"
SO_LETRA = re.compile(r"(?:(?:vers[ãa]o|op[çc][ãa]o|lado|roteiro)\s+)?(?:[a-z]|\d{1,2})", re.IGNORECASE)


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
    return [set(i.values()) for i in itens]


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
    no_gabarito = set().union(*itens)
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
