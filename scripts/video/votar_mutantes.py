import os

PASTA = "scripts/video/dados_de_teste/votar"
MAPA_DO_ROTEIRO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "votar", "mapa-do-roteiro", "mapa_fala.json")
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
        "bloco mais largo que o celular": (('<main id="julgar">', '<main id="julgar"><div style="width:600px">tabela</div>'),),
        "resumo escondido": (("final.hidden = false;", "final.hidden = true;"),),
        "voto trocado no resumo": (("${id}: ${votos[id]}", "${id}: a"),),
    },
    "unico": {
        "erro de código ao abrir": (("</script></html>", "</script><script>naoExiste();</script></html>"),),
        "resumo nunca escrito": (("document.getElementById('estado').textContent = ", "void "),),
    },
    "roteiro": {
        "página sem o resultado do voz": (("data-voz-resultado ", ""),),
        "voz com acusações": (('data-acusacoes="0"', 'data-acusacoes="393"'),),
        "sha256 do mapa quebrado": (('dcaec34"', 'dcaec3"'),),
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
