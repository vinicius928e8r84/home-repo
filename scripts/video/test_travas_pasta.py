import json
import os
import re
import shutil
import tempfile
import unittest

from scripts.video import regras

DOCS = os.path.join(regras.RAIZ, "docs", "video")
TETO = 20000
LINK = re.compile(r"\]\(([^)#]+)\)")


def arquivos(pasta, extensao):
    return sorted(nome for nome in os.listdir(os.path.join(DOCS, pasta)) if nome.endswith(extensao))


def acima_do_teto(base, caminhos):
    return [caminho for caminho in caminhos if os.path.getsize(os.path.join(base, caminho)) > TETO]


def fora_do_indice(indice, nomes):
    return [nome for nome in nomes if f"travas/{nome}" not in indice]


def ler(caminho):
    with open(os.path.join(DOCS, caminho), encoding="utf-8") as arquivo:
        return arquivo.read()


class PastaDeTravas(unittest.TestCase):
    def test_nenhum_arquivo_passa_do_teto(self):
        caminhos = ["travas.md"] + [os.path.join("travas", n) for n in arquivos("travas", ".md")]
        caminhos += [os.path.join("regras", n) for n in arquivos("regras", ".json")]
        self.assertEqual(acima_do_teto(DOCS, caminhos), [])

    def test_o_indice_cita_todos_os_arquivos_da_pasta(self):
        nomes = arquivos("travas", ".md")
        self.assertTrue(nomes)
        self.assertEqual(fora_do_indice(ler("travas.md"), nomes), [])

    def test_o_indice_nao_cita_arquivo_que_nao_existe(self):
        citados = set(re.findall(r"\]\(travas/([^)]+)\)", ler("travas.md")))
        self.assertEqual(citados - set(arquivos("travas", ".md")), set())

    def test_todo_link_relativo_dos_arquivos_existe(self):
        for nome in arquivos("travas", ".md"):
            base = os.path.join(DOCS, "travas")
            for alvo in LINK.findall(ler(os.path.join("travas", nome))):
                with self.subTest(f"{nome} {alvo}"):
                    self.assertTrue(alvo.startswith("http") or os.path.exists(os.path.normpath(os.path.join(base, alvo))))

    def test_mutante_arquivo_novo_fora_do_indice_reprova(self):
        nomes = arquivos("travas", ".md") + ["novo.md"]
        self.assertEqual(fora_do_indice(ler("travas.md"), nomes), ["novo.md"])

    def test_mutante_arquivo_acima_do_teto_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            for nome, bytes_ in (("grande.md", TETO + 1), ("justo.md", TETO)):
                with open(os.path.join(pasta, nome), "w", encoding="utf-8") as arquivo:
                    arquivo.write("a" * bytes_)
            self.assertEqual(acima_do_teto(pasta, ["grande.md", "justo.md"]), ["grande.md"])


class PastaDeRegras(unittest.TestCase):
    def test_o_leitor_junta_todos_os_arquivos_da_pasta(self):
        registro, _ = regras.carregar()
        ids = [regra["id"] for regra in registro["regras"]]
        for nome in arquivos("regras", ".json"):
            with open(os.path.join(DOCS, "regras", nome), encoding="utf-8") as arquivo:
                for regra in json.load(arquivo)["regras"]:
                    self.assertIn(regra["id"], ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_mutante_arquivo_novo_na_pasta_entra_no_registro(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "docs", "video")
            shutil.copytree(DOCS, destino)
            nova = {"id": "regra-nova", "frase": "x", "data": "2026-12-17", "fonte": {"arquivo": "x"}}
            with open(os.path.join(destino, "regras", "novo.json"), "w", encoding="utf-8") as arquivo:
                json.dump({"regras": [nova]}, arquivo)
            registro, _ = regras.carregar(pasta)
        self.assertIn("regra-nova", [regra["id"] for regra in registro["regras"]])

    def test_mutante_tabela_de_arquivo_novo_entra_nas_tabelas(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "docs", "video")
            shutil.copytree(DOCS, destino)
            linha = "| `trava-nova` (#1) | erro | mede | limiar | o mutante que a prova, por escrito |\n"
            with open(os.path.join(destino, "travas", "nova.md"), "w", encoding="utf-8") as arquivo:
                arquivo.write(linha)
            _, tabelas = regras.carregar(pasta)
        self.assertIn("trava-nova", regras.linhas_de_trava(tabelas))


if __name__ == "__main__":
    unittest.main()
