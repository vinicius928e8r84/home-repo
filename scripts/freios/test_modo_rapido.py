import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

from scripts.freios import externos, principal, testes_rapidos
from scripts.freios.apoio_de_teste import RepositorioTemporario, contexto_de_memoria
from scripts.freios.apoio_do_cache import ARQUIVOS
from scripts.freios.contexto import Entrada
from scripts.freios.git import caminhos_alterados, montar_contexto, ponto_de_comparacao


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)
        self.cache = tempfile.TemporaryDirectory()
        self.addCleanup(self.cache.cleanup)

    def preparar_main(self, arquivos):
        for caminho, conteudo in arquivos.items():
            self.repo.adicionar(caminho, conteudo)
        self.repo.commitar("base")
        self.repo.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def rodar(self, *argumentos):
        saida = io.StringIO()
        extra = ["--raiz", str(self.repo.raiz), "--cache", self.cache.name]
        with contextlib.redirect_stdout(saida):
            codigo = principal.main([*argumentos, *extra])
        return codigo, saida.getvalue()


class TesteDosCaminhosAlterados(Base):
    def test_lista_o_que_mudou_desde_a_main_incluindo_o_ainda_nao_commitado(self):
        self.preparar_main({"a.md": "a\n", "b.md": "b\n"})
        self.repo.adicionar("c.md", "c\n")
        self.repo.commitar("nova")
        self.repo.escrever("a.md", "mudou\n")
        self.repo.git("add", "a.md")
        ponto = ponto_de_comparacao(self.repo.raiz, "origin/main")
        self.assertEqual(caminhos_alterados(self.repo.raiz, ponto), {"a.md", "c.md"})

    def test_mudanca_so_na_pasta_de_trabalho_nao_entra_porque_o_push_leva_o_indice_e_os_commits(self):
        self.preparar_main({"a.md": "a\n", "b.md": "b\n"})
        self.repo.escrever("a.md", "so no disco\n")
        ponto = ponto_de_comparacao(self.repo.raiz, "origin/main")
        self.assertEqual(caminhos_alterados(self.repo.raiz, ponto), set())

    def test_contexto_rapido_so_mira_nos_alterados_mas_enxerga_o_repositorio_todo(self):
        self.preparar_main({"a.md": "a\n", "b.md": "b\n"})
        self.repo.adicionar("c.md", "c\n")
        ctx = montar_contexto(self.repo.raiz, "rapido", "origin/main")
        self.assertEqual([e.caminho for e in ctx.alvos], ["c.md"])
        self.assertEqual(sorted(ctx.arquivos), ["a.md", "b.md", "c.md"])

    def test_sem_a_base_o_contexto_rapido_confere_tudo(self):
        self.repo.adicionar("a.md", "a\n")
        ctx = montar_contexto(self.repo.raiz, "rapido", "origin/nao-existe")
        self.assertEqual([e.caminho for e in ctx.alvos], ["a.md"])


class TesteDasFerramentasNoRapido(unittest.TestCase):
    def test_no_rapido_a_ferramenta_recebe_so_os_arquivos_alterados(self):
        with tempfile.TemporaryDirectory() as pasta:
            Path(pasta, "ferramenta.toml").write_text("x", encoding="utf-8")
            ctx = contexto_de_memoria({}, raiz=Path(pasta))
            codigo = "import sys; print(sys.argv[1:]); sys.exit(1)"
            ferramenta = {
                "nome": "falsa", "quando_existe": ["ferramenta.toml"], "comando": [sys.executable, "-c", codigo],
                "alvo_tudo": ["pasta"], "extensoes": [".py"],
            }
            ctx.limites = {**ctx.limites, "ferramentas": [ferramenta]}
            ctx.execucao = "rapido"
            ctx.alvos = [Entrada("a.py"), Entrada("b.md")]
            self.assertIn("['a.py']", externos.verificar(ctx)[0].detalhe)
            ctx.alvos = [Entrada("b.md")]
            self.assertEqual(externos.verificar(ctx), [])


class TesteDosGanchosEDoCI(unittest.TestCase):
    RAIZ = Path(__file__).resolve().parents[2]

    def test_o_pre_push_roda_o_rapido_e_o_pre_commit_continua_igual(self):
        self.assertIn("freios.py --rapido", (self.RAIZ / ".githooks" / "pre-push").read_text())
        self.assertIn("freios.py --commit", (self.RAIZ / ".githooks" / "pre-commit").read_text())

    def test_o_ci_continua_rodando_tudo_e_todos_os_testes(self):
        texto = (self.RAIZ / ".github" / "workflows" / "freios.yml").read_text()
        self.assertIn("freios.py --tudo --sem-testes", texto)
        self.assertIn("python -m unittest discover", texto)
        self.assertNotIn("--rapido", texto)


class TesteDoPushRapido(Base):
    def test_push_vazio_passa_sem_rodar_nenhum_teste_novo(self):
        self.preparar_main(ARQUIVOS)
        self.rodar("--rapido")
        codigo, saida = self.rodar("--rapido")
        self.assertEqual(codigo, 0)
        self.assertIn("0 rodados", saida)
        self.assertIn("tudo certo", saida)

    def test_arquivo_grande_que_ja_estava_na_main_nao_barra_o_push_rapido_mas_barra_o_tudo(self):
        self.preparar_main({**ARQUIVOS, "grande.md": "x" * 20001})
        self.repo.adicionar("pkg/novo.md", "oi\n")
        self.assertEqual(self.rodar("--rapido", "--so", "tamanho")[0], 0)
        self.assertEqual(self.rodar("--tudo", "--so", "tamanho")[0], 0)
        self.repo.escrever("grande.md", "x" * 20002)
        self.repo.git("add", "grande.md")
        self.assertEqual(self.rodar("--rapido", "--so", "tamanho")[0], 1)

    def test_arquivo_alterado_grande_demais_barra_o_push_rapido(self):
        self.preparar_main(ARQUIVOS)
        self.repo.adicionar("pkg/grande.md", "x" * 20001)
        codigo, saida = self.rodar("--rapido", "--so", "tamanho")
        self.assertEqual(codigo, 1)
        self.assertIn("pkg/grande.md", saida)

    def test_so_roda_o_teste_que_depende_do_arquivo_alterado_e_pega_o_defeito(self):
        self.preparar_main(ARQUIVOS)
        self.rodar("--rapido", "--so", "testes")
        self.repo.escrever("pkg/folha.py", "def valor():\n    return 30\n")
        self.repo.git("add", "pkg/folha.py")
        codigo, saida = self.rodar("--rapido", "--so", "testes")
        self.assertEqual(codigo, 1)
        self.assertIn("1 rodados", saida)
        self.assertIn("60 != 2", saida)
        self.assertIn("Conserto:", saida)

    def test_sem_testes_pula_a_verificacao_de_testes(self):
        self.preparar_main(ARQUIVOS)
        _, saida = self.rodar("--rapido", "--sem-testes")
        self.assertNotIn("testes:", saida)

    def test_tudo_mesmo_e_o_mesmo_modo_que_o_tudo(self):
        self.assertEqual(principal.ler_argumentos(["--tudo-mesmo"]).modo, "tudo")
        self.assertEqual(principal.ler_argumentos(["--tudo"]).modo, "tudo")
        self.assertEqual(principal.ler_argumentos(["--rapido"]).modo, "rapido")

    def test_no_rapido_a_verificacao_de_testes_e_a_com_cache(self):
        class Argumentos:
            modo = "rapido"
            so = []
            sem_testes = False

        escolhidas = principal.verificacoes_do_modo(Argumentos)
        self.assertIn(testes_rapidos, escolhidas)
        self.assertNotIn(principal.testes, escolhidas)
        Argumentos.modo = "tudo"
        escolhidas = principal.verificacoes_do_modo(Argumentos)
        self.assertIn(principal.testes, escolhidas)
        self.assertNotIn(testes_rapidos, escolhidas)


if __name__ == "__main__":
    unittest.main()
