import contextlib
import io
import unittest
from unittest import mock

from scripts.freios import de_fora, principal
from scripts.freios.apoio_de_teste import RepositorioTemporario

SLUG = "dono/alvo"
CHAVE_VELHA = "sk-" + "a1B2" * 8
CHAVE_NOVA = "sk-" + "z9Y8" * 8
SKILL = "---\nname: um\ndescription: Faz uma coisa. Use quando pedirem uma coisa.\n---\n\n# Um\n\n{}\n"


def funcao(nome, linhas):
    return f"def {nome}():\n" + "    x = 1\n" * (linhas - 1)


def lista(so_erro_novo):
    return {"para_todos": {}, "repos": {SLUG: {"ligado": True, "so_erro_novo": so_erro_novo, "excecoes": {}}}}


class SoErroNovo(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def na_main(self, arquivos):
        for caminho, conteudo in arquivos.items():
            self.repo.adicionar(caminho, conteudo)
        self.repo.commitar("main")
        self.repo.git("checkout", "-q", "-b", "feature")

    def rodar(self, so, so_erro_novo=True, base="main"):
        saida = io.StringIO()
        argumentos = ["--tudo", "--sem-testes", "--base", base, "--raiz", str(self.repo.raiz), "--repo", SLUG, "--so", so]
        with contextlib.redirect_stdout(saida), mock.patch.object(de_fora, "ler_lista", return_value=lista(so_erro_novo)):
            codigo = principal.main(argumentos)
        return codigo, saida.getvalue()

    def passa(self, so):
        codigo, saida = self.rodar(so)
        self.assertEqual(codigo, 0, saida)
        return saida

    def reprova(self, so, trecho):
        codigo, saida = self.rodar(so)
        self.assertEqual(codigo, 1, saida)
        self.assertIn(trecho, saida)
        return saida

    def test_sem_a_opcao_o_achado_antigo_continua_reprovando(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n"})
        self.assertEqual(self.rodar("segredo", so_erro_novo=False)[0], 1)

    def test_sem_a_main_para_comparar_todo_achado_reprova(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n"})
        codigo, saida = self.rodar("segredo", base="origin/nada")
        self.assertEqual(codigo, 1)
        self.assertIn("sem comparar com a main", saida)

    def test_segredo_antigo_passa_mesmo_mudando_de_linha_e_de_arquivo(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n", "b.js": "y()\n"})
        self.assertIn("✓ segredo (1 no teto da main)", self.passa("segredo"))
        self.repo.adicionar("a.js", "y()\n")
        self.repo.adicionar("b.js", f"y()\n\nx('{CHAVE_VELHA}')\n")
        self.passa("segredo")

    def test_trocar_a_chave_falsa_por_outra_no_mesmo_arquivo_reprova(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n"})
        self.repo.adicionar("a.js", f"x('{CHAVE_NOVA}')\n")
        self.reprova("segredo", "a.js:1: parece chave de API")

    def test_repetir_a_linha_do_segredo_antigo_reprova(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n"})
        self.repo.adicionar("b.js", f"x('{CHAVE_VELHA}')\n")
        self.reprova("segredo", "b.js:1: parece chave de API")

    def test_so_o_segredo_novo_aparece(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n"})
        self.repo.adicionar("a.js", f"x('{CHAVE_VELHA}')\nx('{CHAVE_NOVA}')\n")
        saida = self.reprova("segredo", "a.js:2:")
        self.assertNotIn("a.js:1:", saida)

    def test_funcao_longa_antiga_pode_encolher_mas_nao_crescer(self):
        self.na_main({"a.py": funcao("f", 90)})
        self.repo.adicionar("a.py", funcao("f", 85))
        self.passa("funcoes")
        self.repo.adicionar("a.py", funcao("f", 91))
        self.reprova("funcoes", "piorou: 91 contra 90")

    def test_funcao_longa_em_arquivo_renomeado_passa(self):
        self.na_main({"a.py": funcao("f", 90)})
        self.repo.git("mv", "a.py", "b.py")
        self.passa("funcoes")

    def test_outra_funcao_longa_no_mesmo_arquivo_reprova(self):
        self.na_main({"a.py": funcao("f", 90)})
        self.repo.adicionar("a.py", funcao("f", 70) + funcao("g", 75))
        self.reprova("funcoes", "g: 75 linhas")

    def test_ponteiro_quebrado_antigo_passa_e_o_novo_reprova(self):
        skill = ".agents/skills/um/SKILL.md"
        self.na_main({skill: SKILL.format("Leia `scripts/velho.py`.")})
        self.repo.adicionar_link(".claude/skills/um", "../../.agents/skills/um")
        self.repo.commitar("link")
        self.assertIn("no teto da main", self.passa("skills"))
        texto = SKILL.format("Leia `scripts/velho.py` e `scripts/novo.py`.")
        self.repo.adicionar(skill, texto)
        (self.repo.raiz / skill).write_text(texto, encoding="utf-8")
        saida = self.reprova("skills", "scripts/novo.py")
        self.assertNotIn("scripts/velho.py, which", saida)

    def test_instrucao_acima_do_teto_so_reprova_se_crescer(self):
        self.na_main({"AGENTS.md": "palavra " * 3000})
        self.passa("orcamento")
        self.repo.adicionar("AGENTS.md", "palavra " * 3100)
        self.reprova("orcamento", "piorou")

    def test_o_binario_antigo_pode_mudar_e_um_novo_reprova(self):
        self.na_main({"a.zip": "um\n"})
        self.repo.adicionar("a.zip", "dois\n")
        self.passa("binario")
        self.repo.adicionar("b.zip", "um\n")
        self.reprova("binario", "b.zip")


if __name__ == "__main__":
    unittest.main()
