import re

TIPOS = {"ia": "Soa a IA", "diria": "Eu diria assim", "cortar": "Cortar", "nao-entendi": "Não entendi", "nota": "Nota"}
MARCAS = re.compile(r"`([^`]+)`|\*\*([^*]+)\*\*")


def visivel(texto):
    return MARCAS.sub(lambda m: m.group(1) or m.group(2), texto)


def unidades(roteiro):
    return {f"{item['id']}.{lingua}": visivel(item[lingua])
            for cena in roteiro["cenas"] for parte in cena["partes"] for item in parte["itens"] for lingua in ("en", "pt") if item[lingua]}


def cena_de(unidade):
    return unidade.rpartition("/")[0]


def combina(pedaco, texto):
    return texto[pedaco["de"]:pedaco["ate"]] == pedaco["texto"] and pedaco.get("frase") in (None, texto)


def achar(pedaco, textos, cenas):
    onde = pedaco["u"]
    if onde in textos and combina(pedaco, textos[onde]):
        return pedaco
    if not pedaco.get("frase"):
        return None
    iguais = [u for u, t in textos.items() if u[-3:] == onde[-3:] and combina(pedaco, t)]
    if cena_de(onde) in cenas:
        iguais = [u for u in iguais if cena_de(u) == cena_de(onde)]
    return {**pedaco, "u": iguais[0]} if iguais else None


def ancorar(nota, textos, cenas):
    if not nota["pedacos"]:
        return [] if nota["cena"] in cenas else None
    achados = [achar(p, textos, cenas) for p in nota["pedacos"]]
    return achados if all(achados) else None


def lugar(nota):
    return (nota["tipo"], None if nota["pedacos"] else nota["cena"], tuple((p["u"], p["de"], p["ate"]) for p in nota["pedacos"]))


def juntar_notas(pacotes, disco):
    por_id = dict(disco.get("notas", {}))
    sem_id, trocadas = {}, []
    for nota in (n for pacote in pacotes for n in pacote["notas"]):
        if nota.get("id"):
            if nota["id"] not in por_id or nota["em"] > por_id[nota["id"]]["em"]:
                por_id[nota["id"]] = nota
            continue
        no_disco = [n["texto"].strip() for n in disco.get("notas", {}).values() if lugar(n) == lugar(nota)]
        if not no_disco:
            sem_id[(lugar(nota), nota["texto"].strip())] = nota
        elif nota["texto"].strip() not in no_disco and nota not in trocadas:
            trocadas.append(nota)
    return [n for n in por_id.values() if not n.get("apagada")] + list(sem_id.values()), trocadas


def juntar_aprovadas(pacotes, disco, cenas):
    aprovadas = {i for pacote in pacotes for i in pacote["aprovadas"]}
    for nome, marca in disco.get("cenas", {}).items():
        if marca["ok"] and nome in cenas and marca["sha"] == cenas[nome]["sha"]:
            aprovadas.add(nome)
        else:
            aprovadas.discard(nome)
    return [nome for nome in cenas if nome in aprovadas]


def para_entregar(nota, textos, cenas):
    ancora = ancorar(nota, textos, cenas)
    pedacos = ancora or nota["pedacos"]
    cena = cenas.get(cena_de(ancora[0]["u"]) if ancora else nota["cena"])
    return {"id": nota.get("id"), "em": nota.get("em"), "tipo": nota["tipo"], "cena": cena["id"] if cena else nota["cena"], "titulo": cena["en"] if cena else nota["titulo"],
            "lingua": pedacos[0]["u"][-2:] if pedacos else None, "trecho": " ".join(p["texto"] for p in pedacos),
            "frases": [textos[p["u"]] for p in ancora] if ancora else [p["frase"] for p in pedacos if p.get("frase")], "texto": nota["texto"].strip(), "pedacos": pedacos, "trecho_mudou": ancora is None}


def unir(pacotes, disco, roteiro):
    textos, cenas = unidades(roteiro), {c["id"]: c for c in roteiro["cenas"]}
    ordem_da_cena, ordem_da_frase = list(cenas), list(textos)

    def ordem(nota):
        cena = ordem_da_cena.index(nota["cena"]) if nota["cena"] in cenas else -1
        if nota["trecho_mudou"] or not nota["pedacos"]:
            return (cena, -1, 0)
        return (cena, ordem_da_frase.index(nota["pedacos"][0]["u"]), nota["pedacos"][0]["de"])

    vivas, trocadas = juntar_notas(pacotes, disco)
    notas = sorted((para_entregar(n, textos, cenas) for n in vivas), key=ordem)
    return {"total": len(notas), "aprovadas": juntar_aprovadas(pacotes, disco, cenas), "notas": [{"n": i, **n} for i, n in enumerate(notas, 1)]}, trocadas


def linhas_da_nota(nota):
    alvo = f'"{nota["trecho"]}"' if nota["trecho"] else "a cena inteira"
    linhas = [f"{nota['n']}. {alvo}", f"   {TIPOS.get(nota['tipo'], nota['tipo'])}" + (f": {nota['texto']}" if nota["texto"] else "")]
    inteira = " ".join(nota["frases"])
    if nota["trecho"] and inteira and inteira != nota["trecho"]:
        linhas.append(f'   Na frase: "{inteira}"')
    if nota["trecho_mudou"]:
        linhas.append("   A frase mudou no roteiro: ache o que ficou no lugar dela.")
    return linhas


def markdown(pacote, roteiro):
    nomes = {c["id"]: c["en"] for c in roteiro["cenas"]}
    aprovadas = "; ".join(nomes[i] for i in pacote["aprovadas"])
    linhas = [f"# Notas do dono · {pacote['roteiro']}", "", f"{pacote['total']} notas, {len(pacote['aprovadas'])} de {len(nomes)} cenas aprovadas", "",
              f"Cenas aprovadas, não mexa nelas: {aprovadas}." if aprovadas else "Nenhuma cena aprovada ainda."]
    titulo = None
    for nota in pacote["notas"]:
        if nota["titulo"] != titulo:
            titulo = nota["titulo"]
            linhas += ["", f"## {titulo}", ""]
        linhas += linhas_da_nota(nota)
    return "\n".join(linhas) + "\n"
