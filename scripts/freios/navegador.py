import os
import subprocess
import sys
import unittest
from pathlib import Path

from scripts.freios import partes

RAIZ = Path(__file__).resolve().parents[2]
PASTA = "scripts/posts_x"
NAO_COBRE = (
    ".agents/", ".claude/", ".pi/", "docs/adr/", "docs/video/", "docs/decisoes.md", "docs/fabrica.md", "public-skills/", "wiki/",
    "scripts/aprender/", "scripts/crew", "scripts/decisoes/", "scripts/fabrica/", "scripts/pesquisa/", "scripts/secondmate", "scripts/test_crew", "scripts/test_secondmate",
    "AGENTS.md", "CLAUDE.md", "CODING_STANDARDS.md", "GLOSSARY.md", "model_routing.json",
)
SEGUNDOS = {"test_site": 88, "test_sininho_pagina": 60, "test_pacote_navegador": 44, "test_tela_pagina": 41, "test_tela_pc": 17, "test_tela_desfazer": 16, "test_primeiro_envio": 6}
SEGUNDOS_DOS_OUTROS = 1


def coberto(arquivo):
    return not arquivo.startswith(NAO_COBRE)


def mudados(base, raiz=RAIZ):
    if not base:
        return []
    pedido = ["git", "-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", f"{base}...HEAD"]
    feito = subprocess.run(pedido, cwd=raiz, capture_output=True, text=True, encoding="utf-8", check=False)
    return feito.stdout.splitlines() if feito.returncode == 0 else []


def precisa(arquivos):
    return not arquivos or any(map(coberto, arquivos))


def pesos(testes):
    return {nome: SEGUNDOS.get(nome.rpartition(".")[2], SEGUNDOS_DOS_OUTROS) for nome in map(partes.modulo, testes)}


def da_parte(testes, qual, quantas):
    donos = partes.dividir(pesos(testes), quantas)
    return [teste for teste in testes if donos[partes.modulo(teste)] == qual - 1]


def tocados(evento, dados, raiz=RAIZ):
    if evento == "open":
        textos = [dados[0]]
    elif evento == "subprocess.Popen":
        textos = dados[1] if isinstance(dados[1], (list, tuple)) else [dados[1]]
    else:
        return set()
    inteiros = [os.path.abspath(os.fsdecode(t)) for t in textos if isinstance(t, (str, bytes, os.PathLike))]
    dentro = [t[len(f"{raiz}{os.sep}"):].replace(os.sep, "/") for t in inteiros if t.startswith(f"{raiz}{os.sep}")]
    return {t for t in dentro if not coberto(t)}


def conferir_o_que_abre(vistos):
    class OQueOsTestesAbrem(unittest.TestCase):
        def test_nada_que_a_lista_diz_nao_cobrir(self):
            self.assertEqual(sorted(vistos), [], "tire estes de NAO_COBRE, em scripts/freios/navegador.py: mudá-los precisa rodar o navegador")

    return OQueOsTestesAbrem("test_nada_que_a_lista_diz_nao_cobrir")


def load_tests(_carregador, _testes, _padrao):
    qual, quantas = partes.pedida(os.environ.get("PARTE", ""))
    vistos = set()
    sys.addaudithook(lambda evento, dados: vistos.update(tocados(evento, dados)))
    carregador = unittest.TestLoader()
    testes = list(partes.achatar(carregador.discover(str(RAIZ / PASTA), top_level_dir=str(RAIZ))))
    if carregador.errors:
        raise ImportError("\n".join(carregador.errors))
    meus = da_parte(testes, qual, quantas)
    if not meus:
        raise ValueError(f"a parte {qual} de {quantas} ficou sem nenhum teste")
    sys.stderr.write(f"navegador, parte {qual} de {quantas}: {len(meus)} dos {len(testes)} testes\n")
    return unittest.TestSuite([*meus, conferir_o_que_abre(vistos)])


if __name__ == "__main__":
    print("rodar=sim" if precisa(mudados(os.environ.get("BASE", ""))) else "rodar=nao")
