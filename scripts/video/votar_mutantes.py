import os

PASTA = "scripts/video/dados_de_teste/votar"
DEFEITOS = {
    "quadro": ("el('fim').style.display = 'block'", "el('fim').style.display = ''"),
    "audio": ("final.hidden = false;", "final.hidden = true;"),
    "unico": ("document.getElementById('estado').textContent = ", "void "),
}


def ler_fixtures():
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "votar")
    fixtures = {}
    for nome in DEFEITOS:
        with open(os.path.join(pasta, f"{nome}.html"), encoding="utf-8") as arquivo:
            fixtures[nome] = arquivo.read()
    return fixtures


FIXTURES = ler_fixtures()


def mutante(nome, texto):
    antes, depois = DEFEITOS[nome]
    if texto.count(antes) != 1:
        raise ValueError(f"o defeito de {nome} não acha o trecho {antes!r} exatamente uma vez")
    return texto.replace(antes, depois)
