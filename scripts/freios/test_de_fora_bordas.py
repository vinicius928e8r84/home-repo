import unittest

from scripts.freios.contexto import carregar_json
from scripts.freios.de_fora import excecoes_do_repo


class TesteDasExcecoes(unittest.TestCase):
    def test_o_home_repo_usa_as_proprias_excecoes(self):
        lista = {"para_todos": {"x": [1]}, "repos": {}}
        self.assertEqual(excecoes_do_repo("vinicius928e8r84/home-repo", lista), carregar_json("excecoes.json"))
        self.assertEqual(excecoes_do_repo("vinicius928e8r84/outro", lista), {"x": [1]})


if __name__ == "__main__":
    unittest.main()
