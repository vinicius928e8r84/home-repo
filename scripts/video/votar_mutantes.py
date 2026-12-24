import os

PASTA = "scripts/video/dados_de_teste/votar"
MAPA_DO_ROTEIRO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "votar", "mapa-do-roteiro", "mapa_fala.json")
GABARITO_DO_CEGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "votar", "gabarito-do-cego.json")
DEFEITOS = {
    "quadro": {
        "resumo escondido (16/12)": (("el('fim').style.display = 'block'", "el('fim').style.display = ''"),),
        "trava no meio, resumo sempre visível": (
            ("atual += 1;", "atual = Math.min(atual + 1, 1);"),
            ("el('fim').style.display = 'none';", "el('fim').style.display = 'block';"),
            ("mostrar();\n</script>", "fim(); mostrar();\n</script>"),
        ),
    },
    "audio": {
        "resumo escondido": (("final.hidden = false;", "final.hidden = true;"),),
        "voto trocado no resumo": (("${id}: ${votos[id]}", "${id}: a"),),
    },
    "unico": {
        "resumo nunca escrito": (("document.getElementById('estado').textContent = ", "void "),),
    },
    "roteiro": {
        "página sem o resultado do voz": (("data-voz-resultado ", ""),),
        "voz com acusações": (('data-acusacoes="0"', 'data-acusacoes="393"'),),
        "sha256 do mapa quebrado": (('dcaec34"', 'dcaec3"'),),
    },
    "cego": {
        "concorrente combinado que ficou de fora (24/12)": (('"Neon"]', '"Neon", "Opus 5.6"]'), ("e Neon.", "Neon e Opus 5.6.")),
        "nomes de quem concorre escondidos": (("<p data-voto-concorrentes", "<p hidden data-voto-concorrentes"),),
    },
}


def ler_fixtures():
    pasta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "votar")
    fixtures = {}
    for nome in DEFEITOS:
        with open(os.path.join(pasta, f"{nome}.html"), encoding="utf-8") as arquivo:
            fixtures[nome] = arquivo.read()
    return fixtures


FIXTURES = ler_fixtures()


def mutante(texto, trocas):
    for antes, depois in trocas:
        if texto.count(antes) != 1:
            raise ValueError(f"o defeito não acha o trecho {antes!r} exatamente uma vez")
        texto = texto.replace(antes, depois)
    return texto
