import contextlib
import io
import unittest

from scripts.freios import de_fora, principal
from scripts.freios.apoio_de_teste import RepositorioTemporario
from scripts.freios.contexto import carregar_json

SLUG = "vinicius928e8r84/PerpetualMiner"
GERADOS = ("docs/design/voz/catalogo-textos.json", "docs/design/voz/catalogo.html")
TERCEIRO = "docs/design/voz/notas-global.json"
GRANDE = '{"a": "' + "x " * carregar_json("limites.json")["tamanho"]["bytes_maximos"] + '"}\n'
TOKEN = "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8"


class CatalogoDaVoz(unittest.TestCase):
    def setUp(self):
        self.repo = RepositorioTemporario()
        self.addCleanup(self.repo.limpar)

    def rodar(self, freio, slug=SLUG):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = principal.main(["--tudo", "--so", freio, "--raiz", str(self.repo.raiz), "--repo", slug, "--base", "nenhuma"])
        return codigo, saida.getvalue()

    def test_a_excecao_e_so_dos_dois_caminhos_exatos(self):
        excecoes = de_fora.ler_lista()["repos"][SLUG]["excecoes"]
        self.assertEqual(set(excecoes), {"tamanho"})
        self.assertEqual(tuple(item["glob"] for item in excecoes["tamanho"]), GERADOS)

    def test_os_dois_gerados_passam_acima_do_teto(self):
        for caminho in GERADOS:
            self.repo.adicionar(caminho, GRANDE)
        self.assertEqual(self.rodar("tamanho")[0], 0)

    def test_um_terceiro_grande_na_mesma_pasta_reprova(self):
        for caminho in (*GERADOS, TERCEIRO):
            self.repo.adicionar(caminho, GRANDE)
        codigo, saida = self.rodar("tamanho")
        self.assertEqual(codigo, 1)
        self.assertIn(TERCEIRO, saida)
        self.assertFalse([caminho for caminho in GERADOS if caminho in saida])

    def test_os_mesmos_caminhos_em_outro_repo_reprovam(self):
        for caminho in GERADOS:
            self.repo.adicionar(caminho, GRANDE)
        codigo, saida = self.rodar("tamanho", "dono/outro")
        self.assertEqual(codigo, 1)
        self.assertTrue(all(caminho in saida for caminho in GERADOS))

    def test_segredo_dentro_dos_dois_continua_reprovando(self):
        for caminho in GERADOS:
            self.repo.adicionar(caminho, GRANDE + TOKEN + "\n")
        codigo, saida = self.rodar("segredo")
        self.assertEqual(codigo, 1)
        self.assertTrue(all(caminho in saida for caminho in GERADOS))
        self.assertNotIn(TOKEN, saida)


if __name__ == "__main__":
    unittest.main()
