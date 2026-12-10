import json
import os
import shutil
import subprocess
import sys

COMPACTA_EM = 150000
USO = """Grava o override de compactação no settings.json do Pi, para o worker compactar perto de 150000 tokens de contexto.

Uso: python3 time_compactacao.py [--pi COMANDO] PASTA_DO_PI --roteamento model_routing.json
     python3 time_compactacao.py [--pi COMANDO] PASTA_DO_PI MODELO [MODELO ...]
     python3 time_compactacao.py [--pi COMANDO] --cuidar PASTA_DO_PI MODELO 1|0   (1 grava o que falta, 0 só confere; responde em JSON)
Os modelos têm a forma provedor/id. A reserva de cada modelo é a janela dele (lida de `pi --list-models`) menos 150000;
modelo de janela até 150000 não ganha override. O resto do settings.json fica como está.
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


def numero_de_tokens(texto):
    unidade = dict(K=1000, M=1000000).get(texto[-1:])
    if not unidade:
        raise ValueError("janela de contexto ilegível em `pi --list-models`: %r" % texto)
    return round(float(texto[:-1]) * unidade)


def janelas_do_pi(pasta, pi="pi"):
    pasta_do_pi, nome_do_pi = os.path.split(pi)
    exe = shutil.which(nome_do_pi, path=pasta_do_pi) if pasta_do_pi else shutil.which(nome_do_pi)
    if not exe:
        raise ValueError("não achei o comando %s para ler a janela de contexto dos modelos" % pi)
    saida = subprocess.run([exe, "--list-models"], env=dict(os.environ, PI_CODING_AGENT_DIR=pasta), capture_output=True, text=True, encoding="utf-8", timeout=120)
    if saida.returncode != 0:
        raise ValueError("`%s --list-models` falhou: %s" % (pi, saida.stderr.strip()))
    janelas = {}
    for linha in saida.stdout.splitlines()[1:]:
        partes = linha.split()
        if len(partes) >= 3:
            janelas["%s/%s" % (partes[0], partes[1])] = numero_de_tokens(partes[2])
    return janelas


def reserva_para(janela):
    return janela - COMPACTA_EM if janela > COMPACTA_EM else None


def reservas_que_faltam(pasta, settings, modelos, pi):
    sem = [modelo for modelo in modelos if not tem_reserva(settings, modelo)]
    if not sem:
        return {}
    janelas = janelas_do_pi(pasta, pi)
    desconhecidos = [modelo for modelo in sem if modelo not in janelas]
    if desconhecidos:
        raise ValueError("`%s --list-models` não lista %s, então não sei a janela de contexto" % (pi, ", ".join(desconhecidos)))
    reservas = {modelo: reserva_para(janelas[modelo]) for modelo in sem}
    return {modelo: reserva for modelo, reserva in reservas.items() if reserva}


def faltam(pasta, modelos, pi="pi"):
    return list(reservas_que_faltam(pasta, ler_settings(pasta), modelos, pi))


def gravar(pasta, settings):
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, "settings.json")
    provisorio = caminho + ".novo"
    with open(provisorio, "w", encoding="utf-8", newline="\n") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")
    os.replace(provisorio, caminho)


def garantir(pasta, modelos, pi="pi"):
    settings = ler_settings(pasta)
    reservas = reservas_que_faltam(pasta, settings, modelos, pi)
    if not reservas:
        return []
    compactacao = settings["compaction"] = objeto(settings.get("compaction"))
    overrides = compactacao["modelOverrides"] = objeto(compactacao.get("modelOverrides"))
    for modelo, reserva in reservas.items():
        overrides[modelo] = dict(objeto(overrides.get(modelo)), reserveTokens=reserva)
    gravar(pasta, settings)
    return list(reservas)


def cuidar(pastas, modelo, corrige, pi="pi"):
    resultado = dict(corrigidos=[], faltam=[], erros=[])
    for pasta in pastas:
        try:
            if corrige and garantir(pasta, [modelo], pi):
                resultado["corrigidos"].append(pasta)
            elif not corrige and faltam(pasta, [modelo], pi):
                resultado["faltam"].append(pasta)
        except (OSError, ValueError) as erro:
            resultado["erros"].append("%s: %s" % (pasta, erro))
    return resultado


def mensagem(resultado, modelo):
    partes = []
    if resultado["corrigidos"]:
        partes.append("gravei o override de compactação de %s (compacta perto de %d tokens) em %s" % (modelo, COMPACTA_EM, ", ".join(resultado["corrigidos"])))
    if resultado["faltam"]:
        partes.append("%s não tem override de compactação em %s: o worker só compacta na reserva padrão do Pi" % (modelo, ", ".join(resultado["faltam"])))
    if resultado["erros"]:
        partes.append("não consegui conferir o override de compactação de %s: %s" % (modelo, "; ".join(resultado["erros"])))
    return "; ".join(partes) or None


def cuidar_do_spawn(modelo, roteamento):
    corrige = modelo in modelos_do_roteamento(roteamento)
    return mensagem(cuidar(pastas_do_pi(), modelo, corrige), modelo)


def problemas(pastas, modelos, pi="pi"):
    achados = []
    for pasta in pastas:
        try:
            sem = faltam(pasta, modelos, pi)
        except (OSError, ValueError) as erro:
            achados.append("%s não pôde ser conferido: %s" % (os.path.join(pasta, "settings.json"), erro))
            continue
        achados += ["%s não tem override de compactação para %s" % (os.path.join(pasta, "settings.json"), modelo) for modelo in sem]
    return achados


def modelos_dos_argumentos(argumentos):
    if argumentos[:1] == ["--roteamento"] and len(argumentos) == 2:
        with open(argumentos[1], encoding="utf-8") as f:
            return modelos_do_roteamento(json.load(f))
    return argumentos


def main(argv):
    pi = "pi"
    if argv[:1] == ["--pi"] and len(argv) >= 2:
        pi, argv = argv[1], argv[2:]
    if len(argv) == 4 and argv[0] == "--cuidar":
        print(json.dumps(cuidar([argv[1]], argv[2], argv[3] == "1", pi)))
        return 0
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(USO, end="")
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2
    try:
        modelos = modelos_dos_argumentos(argv[1:])
        gravados = garantir(argv[0], modelos, pi)
        overrides = objeto(objeto(ler_settings(argv[0]).get("compaction")).get("modelOverrides"))
    except (OSError, ValueError) as erro:
        print("erro: %s" % erro, file=sys.stderr)
        return 1
    for modelo in modelos:
        reserva = objeto(overrides.get(modelo)).get("reserveTokens")
        if modelo in gravados:
            print("gravei reserveTokens %d para %s" % (reserva, modelo))
        elif reserva is None:
            print("a janela de %s não passa de %d tokens: sem override de compactação" % (modelo, COMPACTA_EM))
        else:
            print("já tinha override de compactação para %s" % modelo)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
