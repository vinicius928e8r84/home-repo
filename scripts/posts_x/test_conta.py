import json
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


class Renovacao(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.arquivo = Path(temporaria.name) / "posts-x/conta.json"
        self.arquivo.parent.mkdir(mode=0o700)
        self.vencer()
        self.avisos = []

    def vencer(self):
        dados = {"client_id": "c", "client_secret": "s", "acesso": "a", "renovar": "r1", "vence": 0, "id": "1"}
        self.arquivo.write_text(json.dumps(dados), encoding="utf-8")

    def recusar(self, *_):
        raise x_conta.Recusou(400)

    def aceitar(self, *_):
        return {"access_token": "novo", "refresh_token": "r2", "expires_in": 7200}

    def tentar(self, chamar, entregou=True):
        return conta.entrar(self.arquivo, chamar, lambda aviso: self.avisos.append(aviso) or entregou)

    def falhar(self, entregou=True):
        with self.assertRaises(x_conta.PrecisaEntrar):
            self.tentar(self.recusar, entregou)

    def test_renovar_grava_o_vence_e_a_chave_nova_sem_avisar(self):
        self.assertEqual(self.tentar(self.aceitar)[1], {"Authorization": "Bearer novo"})
        gravado = json.loads(self.arquivo.read_text(encoding="utf-8"))
        self.assertEqual((gravado["renovar"], gravado["vence"] > 0, self.avisos), ("r2", True, []))
        self.assertEqual(self.arquivo.stat().st_mode & 0o777, 0o600)

    def test_falha_avisa_uma_vez_sem_mostrar_chave_e_volta_a_avisar_depois_de_um_sucesso(self):
        self.falhar()
        self.falhar()
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("entrar de novo", self.avisos[0])
        self.assertNotIn("r1", self.avisos[0].split())
        self.tentar(self.aceitar)
        self.vencer()
        self.falhar()
        self.assertEqual(len(self.avisos), 2)

    def test_aviso_que_nao_chegou_e_mandado_de_novo(self):
        self.falhar(entregou=False)
        self.falhar()
        self.assertEqual(len(self.avisos), 2)

    def test_aviso_quebrado_nao_esconde_o_erro_do_login(self):
        def quebrar(_):
            raise OSError("sem crew")

        with self.assertRaises(x_conta.PrecisaEntrar):
            conta.entrar(self.arquivo, self.recusar, quebrar)

    def test_sem_conta_conectada_nao_avisa(self):
        self.arquivo.unlink()
        with self.assertRaises(FileNotFoundError):
            self.tentar(self.aceitar)
        self.assertEqual(self.avisos, [])


if __name__ == "__main__":
    unittest.main()
