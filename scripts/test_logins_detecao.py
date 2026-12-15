import unittest

from scripts import test_crew_conversa, test_logins


class TudoOk(test_logins.LoginsCase, test_crew_conversa.ConversaCase):
    def setUp(self):
        super().setUp()
        self.segredos[("Nova-AI", "release")] = ["CHAVE_PRIVADA_DE_ATUALIZACAO"]
        self.segredos[("PerpetualMiner", "publicacao")] = ["ANKIWEB_USUARIO", "ANKIWEB_SENHA", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID"]
        vivo = dict(n=1, vivos=1, criado="2026-12-10", expira="2027-12-13")
        self.pc = dict(arquivo=True, dominios={d: vivo for d in ("dash.cloudflare.com", "ankiweb.net", "github.com")})
        self.logins.estado(True)

    def pedir(self, texto, **extra):
        return self.ask(texto, para="dono", **extra)

    def pedir_mudou(self, texto, motivo):
        return self.pedir(texto, login_mudou=motivo)


class Deteccao(TudoOk):

    def barradas(self, *textos):
        for texto in textos:
            with self.subTest(texto), self.assertRaises(self.crew.Fail) as e:
                self.pedir(texto)
            self.assertTrue(e.exception.error.startswith("já existe: "), e.exception.error)

    def passam(self, *textos):
        for texto in textos:
            with self.subTest(texto):
                self.assertEqual(self.pedir(texto)["para"], "dono")

    def test_plural_de_senha_token_e_segredo_barra(self):
        self.barradas("Me passe as senhas do AnkiWeb", "Preciso dos tokens do Cloudflare", "Quais são os segredos do Nova-AI?")

    def test_chave_e_credencial_barram(self):
        self.barradas("Qual é a chave do Nova-AI?", "Me passe as chaves do Cloudflare", "Preciso da credencial do GitHub", "Faltam as credenciais do AnkiWeb")

    def test_nova_ai_sem_hifen_e_anki_sozinho_barram(self):
        self.barradas("Qual é a chave do Nova AI?", "Me passe a senha do Anki", "Preciso do login no Anki")

    def test_voce_loga_de_novo_barra_com_a_dica_do_login_mudou(self):
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir("O chief deslogou do AnkiWeb (sessão caiu); você loga de novo?")
        self.assertIn("--login-mudou 'motivo'", e.exception.error)
        self.barradas("Você loga no GitHub para mim?", "Pode relogar no Cloudflare?")

    def test_imperativo_de_entrega_ou_troca_barra_e_a_flag_libera(self):
        pedidos = (
            "Crie um token novo do Cloudflare", "Gere outro token do Cloudflare", "Troque a senha do AnkiWeb", "Atualize a chave do Nova AI",
            "Renove o token do Cloudflare", "Rotacione o token do Cloudflare", "Consiga a senha do AnkiWeb",
            "Ponha a senha do AnkiWeb no arquivo", "Coloque o token do Cloudflare no cofre", "Guarde a senha do AnkiWeb na VPS",
            "Cadastre o token do Cloudflare no Environment",
        )
        self.barradas(*pedidos)
        for texto in pedidos:
            with self.subTest(texto):
                self.assertEqual(self.pedir_mudou(texto, "o dono trocou")["para"], "dono")

    def test_todo_verbo_de_entrega_barra_no_imperativo_e_depois_de_pode(self):
        imperativos = "mande envie cole entregue forneça informe compartilhe logue relogue".split()
        self.barradas(*("%s o token do Cloudflare" % v.capitalize() for v in imperativos))
        duas_caras = ("passar manda mandar envia enviar cola colar entrega entregar fornece fornecer informa informar compartilha compartilhar cria criar "
                      "gera gerar troca trocar atualiza atualizar renova renovar rotaciona rotacionar consegue conseguir põe pôr coloca colocar guarda guardar "
                      "cadastra cadastrar").split()
        self.barradas(*("Pode %s o token do Cloudflare?" % v for v in duas_caras))
        self.barradas("Você dá a senha do AnkiWeb?")
        self.passam("O workflow passa o token do Cloudflare ao job; mudo?")

    def test_a_recusa_diz_como_liberar_quando_a_credencial_e_de_outro_sistema(self):
        with self.assertRaises(self.crew.Fail) as e:
            self.pedir("Preciso do token do Cloudflare")
        self.assertIn("--login-mudou 'não é Cloudflare'", e.exception.error)

    def test_perguntas_normais_com_as_palavras_novas_passam(self):
        self.passam(
            "O Cloudflare Workers AI cobra por tokens; posso gastar US$ 5?",
            "O limite de tokens do Cloudflare Workers AI chega a 10 mil por dia; subo?",
            "Gastei 5 mil tokens no Cloudflare para testar; sigo?",
            "O Nova AI vai ler a chave primária da tabela de frases; mudo o esquema?",
            "O Anki vai receber as frases pelo AnkiConnect; posso mudar o formato do cartão?",
            "O Nova AI no iPhone fica pronto sexta; publico?",
            "Posso renomear o campo Frase do Anki?",
        )

    def test_palavra_so_vale_inteira(self):
        self.passam("O AnkiConnect devolve a senha em texto puro?", "O Ankimon mostra o token na tela?")

    def test_token_de_cobranca_nao_esconde_o_pedido_de_login_na_mesma_frase(self):
        self.barradas("O Cloudflare cobra por tokens; me passe a senha do Cloudflare")

    def test_a_flag_libera_o_que_a_deteccao_nova_pega(self):
        for texto in ("Me passe as senhas do AnkiWeb", "Qual é a chave do Nova AI?", "Preciso da credencial do Anki"):
            with self.subTest(texto):
                resposta = self.pedir_mudou(texto, "o dono trocou")
                self.assertEqual(self.crew.decisions()[resposta["id"]]["login_mudou"], "o dono trocou")

    def test_pedir_pelo_nome_do_segredo_barra_mesmo_com_o_servico_colado_a_underline(self):
        self.barradas(
            "Me passe o segredo CLOUDFLARE_API_TOKEN",
            "Preciso do ANKIWEB_SENHA de novo, qual é a senha?",
            "Me passe o segredo CloudFlare_API",
            "Preciso do token do Cloudflare-Pages",
        )

    def test_token_com_por_favor_ou_numero_pequeno_nao_apaga_o_pedido(self):
        self.barradas(
            "Preciso do token por favor: o do Cloudflare",
            "Me manda o token por mensagem, o do Cloudflare",
            "Preciso de 1 token do Cloudflare",
            "Gera 2 tokens do Cloudflare para mim?",
            "Me passa o token de entrada do Cloudflare",
        )

    def test_consumo_de_tokens_e_chave_de_dado_nao_sao_pedido_de_login(self):
        self.passam(
            "Quantos tokens o Nova AI gasta por pergunta?",
            "O modelo do Nova AI tem janela de 200k tokens; troco?",
            "A tradução da chave 'title' no Nova AI está errada; corrijo?",
            "O Anki aceita chaves duplicadas no deck?",
            "Gastei 2 milhões de tokens no Cloudflare; sigo?",
            "Gastei 2 milhões de tokens do Cloudflare; sigo?",
            "O Nova AI usa 5 mil tokens por pergunta; limito?",
        )

    def test_chave_de_atualizacao_do_nova_ai_continua_barrando(self):
        self.barradas("Me passa a chave de atualização", "Me passa a chave privada de atualização do Nova AI")


class CitarOQueFalta(TudoOk):
    def setUp(self):
        super().setUp()
        self.segredos[("PerpetualMiner", "publicacao")] = ["ANKIWEB_USUARIO", "ANKIWEB_SENHA", "CLOUDFLARE_API_TOKEN"]
        self.logins.estado(True)

    def test_citar_o_item_que_falta_libera_so_o_servico_dele(self):
        self.assertEqual(self.pedir("Falta o segredo CLOUDFLARE_ACCOUNT_ID no Cloudflare; você cria?")["para"], "dono")

    def test_citar_pelo_nome_um_item_que_esta_ok_nao_libera_o_servico(self):
        for texto in ("Me passe a senha do AnkiWeb, o ANKIWEB_SENHA de novo", "Preciso do CLOUDFLARE_API_TOKEN do Cloudflare: me passe o segredo"):
            with self.subTest(texto), self.assertRaises(self.crew.Fail) as e:
                self.pedir(texto)
            self.assertTrue(e.exception.error.startswith("já existe: "))

    def test_o_item_que_falta_nao_libera_a_pergunta_sobre_outro_servico(self):
        for texto in (
            "Falta o segredo CLOUDFLARE_ACCOUNT_ID; me passe também a senha do AnkiWeb",
            "Falta CLOUDFLARE_ACCOUNT_ID no Cloudflare e preciso do login do GitHub",
            "Falta CLOUDFLARE_ACCOUNT_ID no repo Nova-AI do GitHub; me passe o segredo do Nova-AI",
        ):
            with self.subTest(texto), self.assertRaises(self.crew.Fail) as e:
                self.pedir(texto)
            self.assertTrue(e.exception.error.startswith("já existe: "))


if __name__ == "__main__":
    unittest.main()
