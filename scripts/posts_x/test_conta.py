import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from scripts.coletor import x_conta
from scripts.posts_x import conta

VOLTA = "https://exemplo.test/volta"


class Login(unittest.TestCase):
    def test_login_proprio_so_com_as_permissoes_de_postar_guardado_com_600(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "posts-x/conta.json"
            entrada = conta.pagina_de_login(VOLTA, arquivo)
            codigo, destino = entrada.enviar("/entrar", {"codigo": entrada.codigo, "client_id": "i", "client_secret": "s"})
            self.assertEqual(codigo, 303)
            escopos = parse_qs(urlsplit(destino).query)["scope"][0].split()
            self.assertEqual(sorted(escopos), ["media", "offline.access", "tweet.read", "tweet.write", "users.read"])
            entrada.salvar({"id": "42", "acesso": "a", "vence": 1e12, "renovar": "r"})
            self.assertEqual(arquivo.stat().st_mode & 0o777, 0o600)
            self.assertEqual(conta.entrar(arquivo), ("42", {"Authorization": "Bearer a"}))
        self.assertNotIn("write", x_conta.ESCOPOS)
        self.assertNotEqual(conta.ARQUIVO, x_conta.ARQUIVO)


if __name__ == "__main__":
    unittest.main()
