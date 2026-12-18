import json
import os
import sys

PERGUNTAS = "perguntas.json"
DECISOES = "decisoes-do-dono.json"
PASTA_DAS_DECISOES = "decisoes"
LIMIARES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "decisao-limiares.json")
CATEGORIAS = ("take", "fala-solta", "recorte", "corte", "motion")
ORIGENS = ("dono", "reaproveitada", "graduada")
TRAVA = "decisao-do-dono"
USO = "python -m scripts.video decisao"


def ler_json(caminho):
    try:
        with open(caminho, encoding="utf-8") as arquivo:
            return json.load(arquivo)
    except (OSError, ValueError) as erro:
        raise ValueError(f"não consegui ler {caminho}: {erro}") from erro


def limiares():
    return ler_json(LIMIARES)


def texto(valor):
    return isinstance(valor, str) and bool(valor.strip())


def numero(valor):
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def lista_de(dados, campo):
    achado = dados.get(campo) if isinstance(dados, dict) else None
    return [x for x in achado if isinstance(x, dict)] if isinstance(achado, list) else []


def problemas_dos_itens(itens):
    achados, vistos = [], set()
    for posicao, item in enumerate(itens):
        nome = item.get("id") if texto(item.get("id")) else f"#{posicao + 1}"
        if nome in vistos:
            achados.append(f"{nome}: id repetido")
        vistos.add(nome)
        if not texto(item.get("id")):
            achados.append(f"{nome}: sem id")
        if item.get("categoria") not in CATEGORIAS:
            achados.append(f"{nome}: categoria {item.get('categoria')!r} fora da lista ({', '.join(CATEGORIAS)})")
        if not numero(item.get("confianca")) or not 0 <= item["confianca"] <= 1:
            achados.append(f"{nome}: confianca precisa ser um número de 0 a 1, a medida que o garimpo deu")
        if not texto(item.get("proposta")):
            achados.append(f"{nome}: sem proposta (o que o sistema escolheu)")
    return achados


def problemas_das_decisoes(decisoes):
    achados = []
    for posicao, decisao in enumerate(decisoes):
        nome = decisao.get("id") if texto(decisao.get("id")) else f"#{posicao + 1}"
        origem = decisao.get("origem", "dono")
        if not texto(decisao.get("id")):
            achados.append(f"{nome}: decisão sem id")
        if not texto(decisao.get("escolha")):
            achados.append(f"{nome}: decisão sem escolha")
        if origem not in ORIGENS:
            achados.append(f"{nome}: origem {origem!r} fora da lista ({', '.join(ORIGENS)})")
        if origem == "dono" and not texto(decisao.get("motivo")):
            achados.append(f"{nome}: decisão do dono sem motivo curto")
        if origem == "dono" and (decisao.get("categoria") not in CATEGORIAS or not texto(decisao.get("proposta"))):
            achados.append(f"{nome}: decisão do dono sem categoria e sem o que o sistema propôs (o placar precisa dos dois)")
    return achados


def abertas(itens, decisoes, lim):
    feitas = {d.get("id") for d in decisoes if texto(d.get("escolha"))}
    return [i for i in itens if i["confianca"] < lim["limiar"][i["categoria"]] and i["id"] not in feitas]


def placar(decisoes, lim):
    grade = lim["graduar"]
    votos = {categoria: [] for categoria in CATEGORIAS}
    for d in decisoes:
        if d.get("origem", "dono") == "dono" and d.get("categoria") in votos:
            votos[d["categoria"]].append(d.get("proposta") == d.get("escolha"))
    saida = {}
    for categoria, lista in votos.items():
        ultimas = lista[-grade["janela"]:]
        n, ok = len(ultimas), sum(ultimas)
        saida[categoria] = {"decisoes": n, "concordou": ok, "graduada": n >= grade["minimo"] and ok * 100 >= grade["concordancia_pct"] * n}
    return saida


def da_historia(historico, item):
    for d in reversed(historico):
        if (d.get("origem", "dono") == "dono" and d.get("categoria") == item["categoria"] and texto(item.get("chave"))
                and d.get("chave") == item["chave"] and d.get("proposta") == item["proposta"] and texto(d.get("escolha"))):
            return d
    return None


def preencher(itens_abertos, historico, pontos, fonte):
    novas = []
    for item in itens_abertos:
        base = {"id": item["id"], "categoria": item["categoria"], "chave": item.get("chave", ""), "proposta": item["proposta"]}
        if pontos[item["categoria"]]["graduada"]:
            p = pontos[item["categoria"]]
            novas.append({**base, "escolha": item["proposta"], "origem": "graduada", "motivo": f"categoria graduada: {p['concordou']} de {p['decisoes']} decisões iguais ao sistema"})
            continue
        anterior = da_historia(historico, item)
        if anterior:
            novas.append({**base, "escolha": anterior["escolha"], "origem": "reaproveitada", "motivo": anterior.get("motivo", ""), "fonte": fonte(anterior)})
    return novas


def carregar_pasta(pasta):
    perguntas = ler_json(os.path.join(pasta, PERGUNTAS))
    caminho = os.path.join(pasta, DECISOES)
    decisoes = ler_json(caminho) if os.path.isfile(caminho) else {"decisoes": []}
    return lista_de(perguntas, "itens"), lista_de(decisoes, "decisoes")


def problemas_da_pasta(pasta):
    itens, decisoes = carregar_pasta(pasta)
    achados = problemas_dos_itens(itens) + problemas_das_decisoes(decisoes)
    if achados:
        return achados
    return [f"{i['id']} ({i['categoria']}, confiança {i['confianca']:.2f}): o dono ainda não decidiu; o sistema propôs: {i['proposta']}" for i in abertas(itens, decisoes, limiares())]


def portao(pasta, seguir=False):
    if not os.path.isfile(os.path.join(pasta, PERGUNTAS)):
        return False, []
    try:
        achados = problemas_da_pasta(pasta)
    except ValueError as erro:
        achados = [str(erro)]
    if not achados:
        return False, []
    from scripts.video import regras

    experimental = regras.experimental(TRAVA)
    cabeca = "decisão do dono" + (" (experimental: não para a montagem)" if experimental else "")
    return not (experimental or seguir), [f"{cabeca}: {a}" for a in achados]


def carregar_historico(pastas):
    historico = []
    for pasta in pastas:
        caminho = os.path.join(pasta, DECISOES)
        historico.extend({**d, "_fonte": caminho} for d in lista_de(ler_json(caminho), "decisoes"))
    return historico


def gravar(pasta, novas):
    caminho = os.path.join(pasta, DECISOES)
    dados = ler_json(caminho) if os.path.isfile(caminho) else {"decisoes": []}
    dados["decisoes"] = lista_de(dados, "decisoes") + novas
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")


def escrever(linha, destino=None):
    (destino or sys.stdout).write(linha + "\n")


def relatorio(pasta, historico, grava):
    lim = limiares()
    itens, decisoes = carregar_pasta(pasta)
    erros = problemas_dos_itens(itens) + problemas_das_decisoes(decisoes)
    if erros:
        for erro in erros:
            escrever(f"decisao: {erro}", sys.stderr)
        return 1
    pontos = placar(historico + decisoes, lim)
    for categoria, p in pontos.items():
        escrever(f"placar {categoria}: {p['concordou']}/{p['decisoes']} iguais ao sistema" + (" (graduada: não pergunta)" if p["graduada"] else ""))
    abertos = abertas(itens, decisoes, lim)
    novas = preencher(abertos, historico, pontos, lambda d: d["_fonte"])
    if grava and novas:
        gravar(pasta, novas)
    for nova in novas:
        escrever(f"{'gravada' if grava else 'a gravar'}: {nova['id']} ({nova['origem']}) -> {nova['escolha']}")
    feitas = {n["id"] for n in novas} if grava else set()
    pendentes = [i for i in abertos if i["id"] not in feitas]
    for item in pendentes:
        escrever(f"ABERTA {item['id']} ({item['categoria']}, confiança {item['confianca']:.2f} < {lim['limiar'][item['categoria']]}): vai para o dono; o sistema propôs: {item['proposta']}")
    escrever(f"decisao: {len(itens)} itens, {len(abertos)} abaixo do limiar sem decisão, {len(pendentes)} ainda abertos")
    return 1 if pendentes else 0


def main(argv):
    historia = []
    while "--historico" in argv:
        posicao = argv.index("--historico")
        historia.append(argv[posicao + 1] if posicao + 1 < len(argv) else "")
        argv = argv[:posicao] + argv[posicao + 2:]
    pastas = [a for a in argv if not a.startswith("--")]
    if len(pastas) != 1 or not os.path.isfile(os.path.join(pastas[0], PERGUNTAS)):
        escrever(f"decisao: diga a pasta com {PERGUNTAS} ({USO} <pasta> [--historico <pasta>]... [--gravar])", sys.stderr)
        return 2
    try:
        return relatorio(pastas[0], carregar_historico(historia), "--gravar" in argv)
    except (ValueError, OSError) as erro:
        escrever(f"decisao: {erro}", sys.stderr)
        return 2
