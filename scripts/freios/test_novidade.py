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

    def test_segredo_antigo_passa_mesmo_mudando_de_linha_no_mesmo_arquivo(self):
        self.na_main({"a.js": f"x('{CHAVE_VELHA}')\n", "b.js": "y()\n"})
        self.assertIn("✓ segredo (1 no teto da main)", self.passa("segredo"))
        self.repo.adicionar("a.js", f"y()\n\nx('{CHAVE_VELHA}')\n")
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

    def test_chave_posta_num_env_que_a_main_ja_tinha_reprova_e_mostra_a_linha(self):
        self.na_main({"engine/.env.example": "OPENAI_API_KEY=\n"})
        self.passa("segredo")
        self.repo.adicionar("engine/.env.example", f"OPENAI_API_KEY={CHAVE_NOVA}\n")
        self.reprova("segredo", "engine/.env.example:1: parece chave de API")

    def test_env_antigo_que_muda_sem_chave_reprova_e_o_que_so_troca_de_pasta_passa(self):
        self.na_main({"engine/.env.example": "OPENAI_API_KEY=\n"})
        self.repo.git("mv", "engine/.env.example", ".env.example")
        self.passa("segredo")
        self.repo.adicionar(".env.example", "OPENAI_API_KEY=\nOUTRA=\n")
        self.reprova("segredo", ".env.example: arquivo de segredo")

    def test_chave_em_arquivo_novo_reprova_mesmo_a_que_saiu_de_outro_arquivo(self):
        self.na_main({"a.md": f"um\nchave {CHAVE_VELHA}\ndois\n"})
        self.repo.adicionar("a.md", "um\ndois\n")
        self.passa("segredo")
        self.repo.adicionar("novo.txt", f"chave {CHAVE_VELHA}\n")
        self.reprova("segredo", "novo.txt:1: parece chave de API")

    def test_arquivo_renomeado_passa_igual_e_reprova_com_chave_nova(self):
        texto = "".join(f"linha {n}\n" for n in range(30)) + f"chave {CHAVE_VELHA}\n"
        self.na_main({"a.md": texto})
        self.repo.git("mv", "a.md", "b.md")
        self.passa("segredo")
        self.repo.adicionar("b.md", texto + f"chave {CHAVE_NOVA}\n")
        self.reprova("segredo", "b.md:32: parece chave de API")

    def test_repetir_no_mesmo_arquivo_a_linha_de_chave_antiga_reprova(self):
        self.na_main({"a.md": f"chave {CHAVE_VELHA}\n"})
        self.repo.adicionar("a.md", f"chave {CHAVE_VELHA}\noi\nchave {CHAVE_VELHA}\n")
        self.reprova("segredo", "a.md:3: parece chave de API")

    def test_trocar_a_chave_dentro_de_um_binario_antigo_reprova(self):
        self.na_main({"a.bin": f"\0\0{CHAVE_VELHA}\0"})
        self.passa("segredo")
        self.repo.adicionar("a.bin", f"\0\0{CHAVE_NOVA}\0")
        self.reprova("segredo", "a.bin: binário com texto que parece chave de API")

    def test_funcao_longa_nao_cresce_no_lugar_de_outra_de_mesmo_nome_que_saiu(self):
        self.na_main({"a.py": funcao("f", 70) + funcao("f", 95)})
        self.passa("funcoes")
        self.repo.adicionar("a.py", funcao("f", 165))
        self.reprova("funcoes", "piorou: 165 contra 95")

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
