import argparse
import json
import os
import re
import sys

MODELOS = {
    "claude-opus-5-6": ("claude-opus-5-5", "Claude Opus 5.6"),
    "claude-sonnet-5-6": ("claude-sonnet-5-5", "Claude Sonnet 5.6"),
}
GATED = (r"^const GATED_MODELS\b[^\n]*= \{\n", r"^\};", '\t"{id}": {{ from: "{origem}", name: "{nome}" }},\n')
ONE_M = (r"^const MEASURED_ONE_M = new Set\(\[\n", r"^\]\);", '\t"{id}",\n')


def ids_do_pi_ai(pasta):
    with open(os.path.join(pasta, "dist", "providers", "data", "anthropic.json"), encoding="utf-8") as f:
        catalogo = json.load(f)
    return {modelo["id"] for grupo in catalogo.values() for modelo in grupo.values()}


def acrescentar(texto, tabela, ids):
    abre, fecha, linha = tabela
    inicio = re.search(abre, texto, re.M)
    fim = inicio and re.compile(fecha, re.M).search(texto, inicio.end())
    if not fim:
        raise ValueError("não achei %s: o pi-claude-bridge mudou, confira o patch" % abre)
    bloco = re.sub(r"//[^\n]*", "", texto[inicio.end():fim.start()])
    novas = "".join(linha.format(id=i, origem=MODELOS[i][0], nome=MODELOS[i][1]) for i in ids if '"%s"' % i not in bloco)
    return texto[:inicio.end()] + novas + texto[inicio.end():]


def aplicar(pasta, ids):
    caminho = os.path.join(pasta, "npm", "node_modules", "pi-claude-bridge", "src", "models.ts")
    with open(caminho, encoding="utf-8", newline="") as f:
        antes = f.read()
    depois = acrescentar(acrescentar(antes, GATED, ids), ONE_M, ids)
    if depois == antes:
        return "já aplicado em %s" % caminho
    with open(caminho + ".novo", "w", encoding="utf-8", newline="") as f:
        f.write(depois)
    os.replace(caminho + ".novo", caminho)
    return "aplicado em %s" % caminho


def main(argv):
    parser = argparse.ArgumentParser(description="Ensina ao pi-claude-bridge os modelos que o catálogo do pi-ai ainda não lista.")
    parser.add_argument("--pi-ai", required=True, help="pasta do pacote @earendil-works/pi-ai que o pi usa")
    parser.add_argument("pastas", nargs="+", help="pastas de agente do pi")
    args = parser.parse_args(argv)
    try:
        listados = ids_do_pi_ai(args.pi_ai)
        faltam = [i for i in MODELOS if i not in listados]
        if not faltam:
            print("o pi-ai já lista %s: nada a fazer" % ", ".join(MODELOS))
            return 0
        for pasta in args.pastas:
            print(aplicar(pasta, faltam))
    except (OSError, ValueError) as erro:
        print("erro: %s" % erro, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
