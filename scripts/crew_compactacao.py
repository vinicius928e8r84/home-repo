import json
import os
import sys

RESERVA = 850000
USO = """Grava o override de compactação (reserveTokens 850000) no settings.json do Pi.

Uso: python3 crew_compactacao.py PASTA_DO_PI --roteamento model_routing.json
     python3 crew_compactacao.py PASTA_DO_PI MODELO [MODELO ...]
     python3 crew_compactacao.py --cuidar PASTA_DO_PI MODELO 1|0   (1 grava o que falta, 0 só confere; responde em JSON)
Os modelos têm a forma provedor/id. O resto do settings.json fica como está.
"""


def modelos_do_roteamento(roteamento):
    rotas = list((roteamento.get("routes") or {}).values()) + list((roteamento.get("on_request") or {}).values())
    return sorted({rota["model"] for rota in rotas if rota.get("model")})


def pastas_do_pi():
    pasta = os.environ.get("PI_CODING_AGENT_DIR")
    if pasta:
        return [pasta]
    casa = os.path.expanduser("~")
    pastas = [os.path.join(casa, ".pi", "agent")]
    do_crew = os.path.join(os.environ.get("CREW_HOME") or os.path.join(casa, ".local", "share", "crew"), "pi-agent")
    return pastas + [do_crew] if os.path.isdir(do_crew) else pastas


def ler_settings(pasta):
    caminho = os.path.join(pasta, "settings.json")
    if not os.path.exists(caminho):
        return {}
    with open(caminho, encoding="utf-8") as f:
        dados = json.load(f)
    if not isinstance(dados, dict):
        raise ValueError("%s não é um objeto JSON" % caminho)
    return dados


def objeto(valor):
    return valor if isinstance(valor, dict) else {}


def tem_reserva(settings, modelo):
    override = objeto(objeto(objeto(settings.get("compaction")).get("modelOverrides")).get(modelo))
    return "reserveTokens" in override


def faltam(pasta, modelos):
    settings = ler_settings(pasta)
    return [modelo for modelo in modelos if not tem_reserva(settings, modelo)]


def gravar(pasta, settings):
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, "settings.json")
    provisorio = caminho + ".novo"
    with open(provisorio, "w", encoding="utf-8", newline="\n") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(provisorio, caminho)


def garantir(pasta, modelos, reserva=RESERVA):
    settings = ler_settings(pasta)
    sem = [modelo for modelo in modelos if not tem_reserva(settings, modelo)]
    if not sem:
        return []
    compactacao = settings["compaction"] = objeto(settings.get("compaction"))
    overrides = compactacao["modelOverrides"] = objeto(compactacao.get("modelOverrides"))
    for modelo in sem:
        overrides[modelo] = dict(objeto(overrides.get(modelo)), reserveTokens=reserva)
    gravar(pasta, settings)
    return sem


def cuidar(pastas, modelo, corrige):
    resultado = dict(corrigidos=[], faltam=[], erros=[])
    for pasta in pastas:
        try:
            if corrige and garantir(pasta, [modelo]):
                resultado["corrigidos"].append(pasta)
            elif not corrige and faltam(pasta, [modelo]):
                resultado["faltam"].append(pasta)
        except (OSError, ValueError) as erro:
            resultado["erros"].append("%s: %s" % (pasta, erro))
    return resultado


def mensagem(resultado, modelo):
    partes = []
    if resultado["corrigidos"]:
        partes.append("gravei o override de compactação (reserveTokens %d) de %s em %s" % (RESERVA, modelo, ", ".join(resultado["corrigidos"])))
    if resultado["faltam"]:
        partes.append("%s não tem override de compactação em %s: o worker só compacta na reserva padrão do Pi" % (modelo, ", ".join(resultado["faltam"])))
    if resultado["erros"]:
        partes.append("não consegui conferir o override de compactação de %s: %s" % (modelo, "; ".join(resultado["erros"])))
    return "; ".join(partes) or None


def cuidar_do_spawn(modelo, roteamento):
    corrige = modelo in modelos_do_roteamento(roteamento)
    return mensagem(cuidar(pastas_do_pi(), modelo, corrige), modelo)


def problemas(pastas, modelos):
    achados = []
    for pasta in pastas:
        try:
            sem = faltam(pasta, modelos)
        except (OSError, ValueError) as erro:
            achados.append("%s não pôde ser lido: %s" % (os.path.join(pasta, "settings.json"), erro))
            continue
        achados += ["%s não tem override de compactação para %s" % (os.path.join(pasta, "settings.json"), modelo) for modelo in sem]
    return achados


def modelos_dos_argumentos(argumentos):
    if argumentos[:1] == ["--roteamento"] and len(argumentos) == 2:
        with open(argumentos[1], encoding="utf-8") as f:
            return modelos_do_roteamento(json.load(f))
    return argumentos


def main(argv):
    if len(argv) == 4 and argv[0] == "--cuidar":
        print(json.dumps(cuidar([argv[1]], argv[2], argv[3] == "1")))
        return 0
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(USO, end="")
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    try:
        modelos = modelos_dos_argumentos(argv[1:])
        gravados = garantir(argv[0], modelos)
    except (OSError, ValueError) as erro:
        print("erro: %s" % erro, file=sys.stderr)
        return 1
    for modelo in modelos:
        print(("gravei reserveTokens %d para %s" % (RESERVA, modelo)) if modelo in gravados else ("já tinha override de compactação para %s" % modelo))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
