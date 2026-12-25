import io
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from scripts.video import cli
from scripts.video.publicar import acesso, envio, uso
from scripts.video.publicar.api import ErroDeEnvio
from scripts.video.publicar.test_envio import ComServidor


class Login(ComServidor):
    def comecar(self):
        return {k: v[0] for k, v in parse_qs(urlsplit(acesso.comecar(self.pasta)).query).items()}

    def terminar(self, consulta):
        return acesso.terminar(f"{acesso.VOLTA}?{consulta}\n", self.pasta, self.base + "/token")

    def test_login_completo_guarda_so_o_acesso_fechado(self):
        pedido = self.comecar()
        self.assertEqual((pedido["access_type"], pedido["code_challenge_method"], pedido["scope"]), ("offline", "S256", acesso.ESCOPO))
        self.mundo.troca = {"refresh_token": "novo", "scope": acesso.ESCOPO}
        self.terminar(f"state={pedido['state']}&code=c")
        self.assertEqual(acesso.ler_segredo(self.pasta / "acesso.json", ""), {"refresh_token": "novo"})
        self.assertEqual((self.pasta / "acesso.json").stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.pasta / "pendente.json").exists())

    def test_volta_errada_e_permissao_desmarcada(self):
        pedido = self.comecar()
        self.mundo.troca = {"refresh_token": "novo", "scope": "outro"}
        for consulta in ("state=x&code=c", f"state={pedido['state']}&error=access_denied", f"state={pedido['state']}&code=c"):
            with self.subTest(consulta=consulta), self.assertRaises(ErroDeEnvio):
                self.terminar(consulta)
        self.assertEqual(acesso.ler_segredo(self.pasta / "acesso.json", ""), {"refresh_token": "r"})

    def test_acesso_vencido_pede_novo_login_e_arquivo_aberto_e_recusado(self):
        self.mundo.troca = {"error": "invalid_grant"}
        self.recusa("entrar de novo")
        (self.pasta / "acesso.json").chmod(0o644)
        self.recusa("chmod 600")


class Comando(ComServidor):
    def rodar(self, *argv):
        saida, erro = io.StringIO(), io.StringIO()
        with mock.patch("os.nice"), redirect_stdout(saida), redirect_stderr(erro):
            codigo = cli.main(["publicar", *argv])
        return codigo, saida.getvalue() + erro.getvalue()

    def test_o_envio_nasce_desligado(self):
        with mock.patch.object(envio, "enviar") as enviar:
            codigo, texto = self.rodar("enviar", str(self.pasta / "pacote.json"))
        self.assertEqual(codigo, 1)
        self.assertIn("desligado", texto)
        enviar.assert_not_called()

    def test_codigo_de_saida_diz_se_a_leitura_fechou(self):
        for resultado, esperado in ((("l", [], []), 0), (("l", [], ["falta"]), 3), (("l", ["erro"], []), 1)):
            with mock.patch.object(uso, "ligado", return_value=True), mock.patch.object(envio, "enviar", return_value=resultado):
                self.assertEqual(self.rodar("enviar", str(self.pasta / "pacote.json"))[0], esperado)

    def test_canal_diz_se_falta_o_telefone(self):
        for situacao, esperado in (("allowed", 0), ("eligible", 1), ("disallowed", 1)):
            canal = {"id": "UC", "snippet": {"title": "t"}, "status": {"longUploadsStatus": situacao}}
            with mock.patch.object(envio, "ler_canal", return_value=canal):
                self.assertEqual(self.rodar("canal")[0], esperado)
