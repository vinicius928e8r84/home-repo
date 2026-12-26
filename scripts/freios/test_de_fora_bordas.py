import unittest

from scripts.freios.contexto import carregar_json
from scripts.freios.de_fora import excecoes_do_repo


class TesteDasExcecoes(unittest.TestCase):
    def test_o_home_repo_usa_as_proprias_excecoes(self):
        lista = {"para_todos": {"x": [1]}, "repos": {}}
        for slug in ("itsfromvinicius/home-repo", "vinicius928e8r84/home-repo"):
            self.assertEqual(excecoes_do_repo(slug, lista), carregar_json("excecoes.json"))
        self.assertEqual(excecoes_do_repo("itsfromvinicius/outro", lista), {"x": [1]})


if __name__ == "__main__":
    unittest.main()
