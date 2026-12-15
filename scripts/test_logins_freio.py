import os
import unittest

from scripts.test_logins import LoginsCase
from scripts.test_crew_conversa import ConversaCase


class Freio(LoginsCase, ConversaCase):
    def setUp(self):
        super().setUp()
        self.logins.estado(True)

    def pedir(self, texto, para="dono"):
        return self.ask(texto, para=para)

    def test_recusa_pedir_ao_dono_o_login_que_ja_existe(self):
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir("Preciso que você faça login no Cloudflare para eu publicar")
        self.assertEqual(e.exception.error, "já existe: sessão de dash.cloudflare.com no perfil Edge do chief no PC. "
                         "Se o login mudou (expirou, foi revogado, trocou), repita com --login-mudou 'motivo'. "
                         "Se a credencial pedida é de outro sistema, repita com --login-mudou 'não é Cloudflare'")
        self.assertEqual(self.crew.decisions(), {})

    def test_recusa_pelo_segredo_que_ja_esta_no_github(self):
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir("Qual é o token de atualização da chave privada de atualização do Nova-AI? preciso do segredo")
        self.assertTrue(e.exception.error.startswith("já existe: segredo CHAVE_PRIVADA_DE_ATUALIZACAO no Environment release do repo Nova-AI. "))

    def test_passa_quando_o_cache_diz_falta(self):
        self.assertEqual(self.pedir("Preciso do login do GitHub")["para"], "dono")

    def test_segredo_que_so_existe_pela_metade_nao_recusa(self):
        self.assertEqual(self.pedir("Me passe a senha do AnkiWeb, por favor")["para"], "dono")

    def test_recusa_quando_todos_os_segredos_do_servico_existem(self):
        self.segredos[("PerpetualMiner", "publicacao")] = ["ANKIWEB_USUARIO", "ANKIWEB_SENHA"]
        self.logins.estado(True)
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir("Me passe a senha do AnkiWeb, por favor")
        self.assertEqual(e.exception.error, "já existe: segredo ANKIWEB_USUARIO no Environment publicacao do repo PerpetualMiner; "
                         "segredo ANKIWEB_SENHA no Environment publicacao do repo PerpetualMiner. Se o login mudou (expirou, foi revogado, trocou), "
                         "repita com --login-mudou 'motivo'. Se a credencial pedida é de outro sistema, repita com --login-mudou 'não é AnkiWeb'")

    def test_passa_quando_a_pergunta_nao_fala_de_login(self):
        self.assertEqual(self.pedir("Posso publicar a extensão no Cloudflare agora?")["para"], "dono")

    def test_passa_quando_o_servico_nao_esta_na_lista(self):
        self.assertEqual(self.pedir("Preciso da senha do Netflix")["para"], "dono")

    def test_nao_trava_pergunta_ao_chief(self):
        self.assertEqual(self.pedir("O token do Cloudflare já existe?", para="chief")["para"], "chief")

    def test_sem_cache_nao_recusa(self):
        os.remove(os.path.join(self.state, "_logins.json"))
        self.assertEqual(self.pedir("Preciso do login do Cloudflare")["para"], "dono")

    def tudo_ok(self):
        self.segredos[("Nova-AI", "release")] = ["CHAVE_PRIVADA_DE_ATUALIZACAO"]
        self.segredos[("PerpetualMiner", "publicacao")] = ["ANKIWEB_USUARIO", "ANKIWEB_SENHA", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"]
        vivo = dict(n=1, vivos=1, criado="2026-12-10", expira="2027-12-13")
        self.pc = dict(arquivo=True, dominios={d: vivo for d in ("dash.cloudflare.com", "ankiweb.net", "github.com")})
        self.logins.estado(True)

    def test_pergunta_legitima_com_tudo_ok_passa(self):
        self.tudo_ok()
        for texto in (
            "O Cloudflare Workers AI cobra por tokens; posso gastar US$ 5?",
            "Os logins do GitHub Actions estão falhando; reviso amanhã?",
        ):
            with self.subTest(texto):
                self.assertEqual(self.pedir(texto)["para"], "dono")

    def test_pedido_de_entregar_de_novo_continua_barrado_com_tudo_ok(self):
        self.tudo_ok()
        for texto in (
            "Preciso do login do Cloudflare", "Me passe a senha do AnkiWeb", "Qual é o segredo do Nova-AI?", "Você pode logar no GitHub para mim?",
            "Me passa de novo o token do Cloudflare? Vou trocar de máquina",
            "Preciso do login do Cloudflare; o prazo vence sexta",
            "Me passe a senha do AnkiWeb em troca do relatório",
            "Pode renovar meu acesso: preciso do login do GitHub",
        ):
            with self.subTest(texto), self.assertRaises(self.crew.Fail):
                self.pedir(texto)

    def test_login_que_mudou_so_passa_com_a_flag_e_o_motivo_fica_gravado(self):
        self.tudo_ok()
        for texto in (
            "A senha do AnkiWeb expirou; você troca e atualiza o segredo?",
            "Preciso trocar o token do Cloudflare: o atual não tem permissão de Pages",
            "O token do Cloudflare foi revogado; você gera outro?",
            "A chave do Nova-AI venceu; você rotaciona o segredo?",
            "O chief deslogou do AnkiWeb (sessão caiu); você loga de novo?",
        ):
            with self.subTest(texto):
                with self.assertRaises(self.crew.Fail) as e:
                    self.pedir(texto)
                self.assertIn("--login-mudou 'motivo'", e.exception.error)
                resposta = self.pedir_mudou(texto, "mudou: " + texto)
                self.assertEqual(self.crew.decisions()[resposta["id"]]["login_mudou"], "mudou: " + texto)

    def test_pergunta_que_cita_o_segredo_que_falta_passa_mesmo_com_a_sessao_ok(self):
        self.tudo_ok()
        self.segredos[("Nova-AI", "release")] = []
        self.logins.estado(True)
        self.assertEqual(self.pedir("Falta o segredo CHAVE_PRIVADA_DE_ATUALIZACAO no repo Nova-AI; você gera?")["para"], "dono")
        self.assertEqual(self.pedir("Falta a chave privada de atualização no Nova-AI: me passe o segredo")["para"], "dono")
        with self.assertRaises(self.crew.Fail):
            self.pedir("Me passe o segredo do GitHub")

    def test_pergunta_que_cita_a_sessao_que_falta_passa(self):
        self.tudo_ok()
        self.pc = dict(arquivo=True, dominios={})
        self.logins.estado(True)
        self.assertEqual(self.pedir("Preciso do login em github.com")["para"], "dono")

    def test_login_mudou_passa_e_fica_registrado_na_decisao(self):
        self.tudo_ok()
        resposta = self.pedir_mudou("Preciso do login do Cloudflare", "o dono trocou a senha ontem")
        self.assertEqual(self.crew.decisions()[resposta["id"]]["login_mudou"], "o dono trocou a senha ontem")

    def pedir_mudou(self, texto, motivo):
        return self.ask(texto, para="dono", login_mudou=motivo)

    def test_login_mudou_sem_motivo_e_recusado(self):
        self.tudo_ok()
        for motivo in ("", "   "):
            with self.assertRaises(self.crew.Fail) as e:
                self.pedir_mudou("Preciso do login do Cloudflare", motivo)
            self.assertIn("--login-mudou pede o motivo", e.exception.error)
        self.assertEqual(self.crew.decisions(), {})

    def test_decisao_sem_a_saida_nao_leva_o_campo(self):
        resposta = self.pedir("Posso publicar agora?")
        self.assertNotIn("login_mudou", self.crew.decisions()[resposta["id"]])

    def test_cache_com_nao_conferido_nao_recusa(self):
        self.pc = self.logins.Indisponivel("fora")
        self.logins.estado(True)
        self.assertEqual(self.pedir("Preciso do login do Cloudflare")["para"], "dono")


if __name__ == "__main__":
    unittest.main()
