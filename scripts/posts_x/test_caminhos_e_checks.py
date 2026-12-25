import json
import struct
from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from scripts.posts_x import api, app, checks, conectar, conferir, conta, escolha, fila, marcar, publicar, revisar, saiu, toque
from scripts.posts_x.test_toque import ComToque

LONGO = "my agents found sixteen bugs before lunch and nobody asked them to"
QUASE = "my agents found sixteen bugs before lunch and nobody told them to"


def png(largura, altura):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", largura, altura) + b"resto"


class DoApp(ComToque):
    def setUp(self):
        super().setUp()
        remendo = mock.patch.object(conectar, "conectado", lambda *_: conta.ARROBA)
        remendo.start()
        self.addCleanup(remendo.stop)
        (self.pasta / toque.PROVADO).write_text("texto\nimagem\nthread\n", encoding="utf-8")

    def dados(self, numero="a"):
        return next(p for p in app.dados(self.pasta)["posts"] if p["id"] == numero)

    def check(self, nome, numero="a"):
        return next(c for c in self.dados(numero)["checks"] if c["id"] == nome)

    def pedir(self, acao, **mais):
        tela = self.dados(mais.get("id", "a"))
        pedido = {"id": tela["id"], "versao": tela["versao"], "selo": tela["selo"], "aparelho": "celular"} | mais
        return app.agir(self.pasta, acao, pedido, self.caminhos())[0]

    def versao(self, **mais):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][-1] |= mais
        revisar.gravar(self.pasta, dados)

    def outro_post(self, frase):
        dados = revisar.ler(self.pasta)
        versao = {"n": 1, "texto": frase, "imagem": "", "mudou": ""}
        novo = {"id": "b", "titulo": "B", "estado": "aprovado", "versoes": [versao], "comentarios": []}
        dados["posts"].append(novo | {"opcoes": {"textos": [], "imagens": []}})
        revisar.gravar(self.pasta, dados)

    def marcar_para(self, numero, horas, **mais):
        quando = marcar.agora_no_fuso(self.pasta) + timedelta(hours=horas)
        return self.pedir("agendar", id=numero, dia=f"{quando:%Y-%m-%d}", hora=f"{quando:%H:%M}", caminho="api", **mais)

    def recusa(self, frase, acao, **mais):
        with self.assertRaisesRegex(revisar.Recusa, frase):
            self.pedir(acao, **mais)
        self.assertEqual(self.enviados(), [])


class Traducao(DoApp):
    def test_a_traducao_vai_para_a_tela_e_nunca_para_o_x(self):
        self.assertEqual(self.dados()["pt"], "")
        self.versao(pt="primeira parte")
        self.assertEqual(self.dados()["pt"], "primeira parte")
        self.pedir("agora", caminho="api")
        self.assertNotIn("primeira", json.dumps(self.enviados()))


class Caminhos(DoApp):
    def test_sem_escolha_nao_ha_padrao(self):
        self.assertEqual((app.dados(self.pasta)["caminho_padrao"], self.dados()["caminho"]), ("", ""))

    def test_escolha_do_post_nao_muda_o_padrao_e_lembrar_muda(self):
        self.pedir("caminho", caminho="mao")
        self.assertEqual((app.dados(self.pasta)["caminho_padrao"], self.dados()["caminho"]), ("", "mao"))
        self.outro_post(LONGO)
        self.pedir("caminho", id="b", caminho="api", lembrar=True)
        self.assertEqual((app.dados(self.pasta)["caminho_padrao"], self.dados()["caminho"]), ("api", "mao"))

    def test_robo_com_sessao_mas_sem_prova_continua_desligado(self):
        (self.pasta / toque.PROVADO).unlink()
        robo = next(c for c in escolha.lista(self.pasta) if c["id"] == "site")
        self.assertEqual((robo["pronto"], robo["motivo"]), (False, "ainda não ligado"))
        for acao in ("caminho", "agora", "agendar"):
            self.recusa("ainda não ligado", acao, caminho="site", dia="2099-01-01", hora="12:00")
        self.assertIsNone(self.dados()["agenda"])

    def test_robo_so_acende_com_texto_imagem_e_thread_provados(self):
        casos = {"": False, "texto": False, "texto imagem": False, "texto thread": False, "thread imagem texto": True}
        for provas, pronto in casos.items():
            (self.pasta / toque.PROVADO).write_text(provas, encoding="utf-8")
            robo = next(c for c in escolha.lista(self.pasta) if c["id"] == "site")
            self.assertEqual(robo["pronto"], pronto, provas)

    def test_padrao_do_dono_nao_muda_o_do_publicador(self):
        self.pedir("caminho", caminho="site", lembrar=True)
        self.assertEqual(publicar.caminho_de(fila.ler(self.pasta), {}), "api")

    def test_agente_do_pc_aparece_desligado_com_motivo(self):
        pc = next(c for c in escolha.lista(self.pasta) if c["id"] == "pc")
        self.assertEqual((pc["pronto"], pc["motivo"]), (False, escolha.SEM_AGENTE))
        self.recusa("não está pronto", "caminho", caminho="pc")
        self.recusa("não está pronto", "agora", caminho="pc")

    def test_robo_sem_sessao_fica_desligado_e_nao_vira_api(self):
        with mock.patch.object(toque, "pronto", lambda caminho: caminho == "api"):
            robo = next(c for c in escolha.lista(self.pasta) if c["id"] == "site")
            self.assertEqual(robo["motivo"], escolha.SEM_SESSAO)
            self.recusa("não está pronto", "agora", caminho="site")

    def test_caminho_parado_mostra_o_motivo(self):
        (self.pasta / "PARADO-site").write_text("captcha", encoding="utf-8")
        self.assertIn("captcha", next(c for c in escolha.lista(self.pasta) if c["id"] == "site")["motivo"])

    def test_agendado_guarda_o_caminho_escolhido(self):
        quando = marcar.agora_no_fuso(self.pasta) + timedelta(days=1)
        resposta = self.pedir("agendar", dia=f"{quando:%Y-%m-%d}", hora="12:00", caminho="site")
        self.assertIn("pelo robô", resposta["aviso"])
        self.assertEqual((self.dados()["caminho"], fila.ler(self.pasta)["posts"][0]["toque"]), ("site", "site"))


class ChecksAntes(DoApp):
    def test_tudo_certo(self):
        self.assertEqual([c for c in self.dados()["checks"] if not c["ok"]], [])

    def test_igual_a_um_marcado_nao_vai(self):
        self.outro_post("First  part")
        self.marcar_para("a", 5)
        self.assertIn("Igual a um post que marcado para", self.check("duplicado", "b")["frase"])
        self.recusa("Igual", "agora", id="b", caminho="api", ciente=True)

    def test_igual_a_um_que_ja_saiu_nao_vai_na_segunda_parte(self):
        saiu.anotar_na_mao(self.pasta, marcar.agora_no_fuso(self.pasta).isoformat(), "second part", None)
        self.recusa("Igual a um post que já saiu", "agora", caminho="api", ciente=True)

    def test_quase_igual_pede_confirmacao(self):
        self.outro_post(QUASE)
        self.marcar_para("b", 5)
        self.versao(texto=LONGO)
        self.assertIn("Quase igual", self.check("duplicado")["frase"])
        self.recusa("Quase igual", "agora", caminho="api")
        self.assertTrue(self.pedir("agora", caminho="api", ciente=True)["publicado"])

    def test_quase_igual_ao_que_o_coletor_leu_na_conta(self):
        bruto = self.pasta.parent / "bruto"
        bruto.mkdir()
        campos = {"tipo": "post", "id": "x:9", "texto": QUASE, "data": "2026-01-02T10:00:00Z", "fonte": "x", "link": "", "autor": "eu"}
        (bruto / "x.jsonl").write_text(json.dumps(campos) + "\n", encoding="utf-8")
        with mock.patch.object(checks.guarda, "ler", lambda _: [campos]):
            self.versao(texto=LONGO)
            self.assertIn("Quase igual a um post que já saiu em 02/01/2026", self.check("duplicado")["frase"])

    def test_texto_diferente_nao_e_parecido(self):
        self.assertLess(checks.semelhanca(LONGO, "you gotta test the tests too or they lie to you"), checks.PARECIDO)

    def test_tamanho(self):
        self.versao(texto="a" * 281)
        self.assertIn("281", self.check("tamanho")["frase"])
        self.recusa("281", "agora", caminho="api")

    def test_link(self):
        self.versao(texto="see https://example.com now")
        self.assertFalse(self.check("link")["ok"])
        self.recusa("link", "agora", caminho="api")

    def test_imagem_que_sumiu_nao_sai(self):
        (self.pasta / "revisar/img" / revisar.ler(self.pasta)["posts"][0]["versoes"][-1]["imagem"]).unlink()
        self.assertEqual(self.check("imagem")["frase"], "Falta a imagem da parte 1")
        self.recusa("Falta a imagem", "agora", caminho="api")

    def test_imagem_trocada_no_disco_nao_sai(self):
        (self.pasta / "revisar/img" / revisar.ler(self.pasta)["posts"][0]["versoes"][-1]["resposta"]["imagem"]).write_bytes(b"\x89PNG x")
        self.recusa("parte 2 não é a que foi guardada", "agora", caminho="api")

    def test_conta_desconectada_aparece(self):
        with mock.patch.object(conectar, "conectado", lambda *_: None):
            self.assertFalse(self.check("conta")["ok"])

    def test_mudou_depois_do_sim(self):
        self.marcar_para("a", 5)
        self.assertTrue(self.check("aprovado")["ok"])
        self.versao(n=2, texto="other words here")
        self.assertIn("mudou", self.check("aprovado")["frase"])

    def test_vaga_livre_e_vaga_ocupada(self):
        self.assertTrue(self.dados()["vaga"]["agora"])
        self.outro_post(LONGO)
        self.pedir("agora", caminho="api")
        vaga, agora = self.dados("b")["vaga"], marcar.agora_no_fuso(self.pasta)
        self.assertFalse(vaga["agora"])
        self.assertGreaterEqual(marcar.momento_escolhido(self.pasta, vaga["dia"], vaga["hora"]), agora + timedelta(minutes=29))

    def test_vaga_do_x_so_conta_o_que_saiu_no_x(self):
        agora = marcar.agora_no_fuso(self.pasta)
        for quantas in (1, publicar.POSTS_POR_DIA):
            for rede, livre in (("tiktok", True), (fila.DO_X, False)):
                saida = {"post": "z", "rede": rede, "quando": (agora - timedelta(minutes=5)).isoformat(), "situacao": "saiu"}
                fila.gravar({"posts": [], "registro": [saida] * quantas, "gasto": {}}, self.pasta)
                self.assertEqual(self.dados()["vaga"]["agora"], livre, (rede, quantas))

    def test_vaga_pula_o_que_ja_esta_marcado(self):
        self.outro_post(LONGO)
        self.marcar_para("b", 0.2)
        vaga = self.dados()["vaga"]
        marcado = fila.momento(fila.ler(self.pasta)["posts"][0]["quando"])
        self.assertFalse(vaga["agora"])
        self.assertGreaterEqual(abs(marcar.momento_escolhido(self.pasta, vaga["dia"], vaga["hora"]) - marcado), publicar.ESPACO)


class NaMao(DoApp):
    def test_abre_o_x_com_o_texto_e_nenhum_outro_caminho_envia(self):
        endereco = urlsplit(self.pedir("mao")["abrir"])
        self.assertEqual((endereco.netloc, endereco.path), ("x.com", "/intent/post"))
        self.assertEqual(parse_qs(endereco.query), {"text": ["first part"]})
        self.assertTrue(self.dados()["postando"])
        self.recusa("à mão", "agora", caminho="api")
        self.recusa("à mão", "agora", caminho="site")

    def test_aberto_a_mao_barra_ate_o_que_ja_estava_pronto_na_fila(self):
        self.marcar_para("a", 1)
        guardado = fila.ler(self.pasta)
        self.pedir("tirar")
        self.pedir("mao")
        fila.gravar(guardado, self.pasta)
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(hours=1, minutes=1))
        self.assertEqual(self.x.pedidos, [])
        self.assertIn("à mão", self.agenda()["aviso"])

    def test_aberto_a_mao_no_meio_da_thread_segura_a_segunda_parte(self):
        pasta = self.pasta

        class AbreNoMeio(api.Api):
            def publicar(self, parte, anexo=None, resposta_a=None):
                feito = super().publicar(parte, anexo, resposta_a)
                (pasta / fila.ABERTOS).write_text('{"a": "celular"}', encoding="utf-8")
                return feito

        self.tocar(AbreNoMeio)
        self.assertEqual(self.no_ar(), ["first part"])
        self.assertIn("à mão", self.agenda()["aviso"])

    def test_marcado_nao_abre_a_mao(self):
        self.marcar_para("a", 5)
        self.recusa("Tire da agenda", "mao")

    def test_texto_que_mudou_nao_abre(self):
        self.recusa("mudou", "mao", selo="outro")
        self.assertFalse(self.dados()["postando"])

    def test_outro_aparelho_nao_abre_de_novo(self):
        self.pedir("mao")
        self.recusa("outro aparelho", "mao", aparelho="pc")

    def test_postei_vira_postado_e_nao_sai_mais(self):
        self.pedir("mao")
        self.pedir("postei")
        post = self.dados()
        self.assertEqual((post["estado"], post["postando"], post["saida"]["situacao"]), ("postado", False, "falta"))
        self.recusa("já saiu", "agora", caminho="api")

    def test_nao_postei_devolve_aos_outros_caminhos(self):
        self.pedir("mao")
        self.pedir("liberar")
        self.assertTrue(self.pedir("agora", caminho="api")["publicado"])

    def test_achado_no_x_fecha_sozinho(self):
        self.pedir("mao")
        um = self.x.publicar({"text": "first part", "media": {"media_ids": ["m1"]}})
        self.x.publicar({"text": "second part", "media": {"media_ids": ["m2"]}, "reply": {"in_reply_to_tweet_id": um}})
        self.assertEqual(self.pedir("conferir")["frase"], conferir.PRONTO)
        post = self.dados()
        self.assertEqual((post["estado"], post["postando"], len(post["saida"]["links"])), ("postado", False, 2))
        self.assertTrue(all(linha["id"] for linha in saiu.ler(self.pasta)))

    def test_nao_achado_no_x_continua_preso(self):
        self.pedir("mao")
        self.assertEqual(self.pedir("conferir")["situacao"], "nao_sei")
        depois = marcar.agora_no_fuso(self.pasta) + timedelta(minutes=20)
        ficha = conferir.conferir(self.pasta, "a", self.caminhos(), depois)[0]
        self.assertEqual((ficha["situacao"], self.dados()["postando"]), ("nao_saiu", True))


class ChecksDepois(DoApp):
    def setUp(self):
        super().setUp()
        um, dois = (revisar.guardar_imagem(self.pasta, png(*lados)) for lados in ((900, 900), (1600, 900)))
        self.versao(imagem=um, resposta={"texto": "second part", "imagem": dois})

    def conferir_depois_de(self, mexer=lambda: None):
        self.pedir("agora", caminho="api")
        mexer()
        return self.pedir("conferir")

    def test_saiu_conferido_com_link_e_custo(self):
        antes = fila.ler(self.pasta)["gasto"]
        ficha = self.conferir_depois_de()
        self.assertEqual((ficha["situacao"], ficha["falhas"], len(ficha["links"])), ("conferido", [], 2))
        saida = self.dados()["saida"]
        self.assertEqual((saida["frase"], saida["custo_usd"]), ("Saiu, conferido", 0.002))
        self.assertGreater(sum(fila.ler(self.pasta)["gasto"].values()), sum(antes.values()))

    def test_leitura_cobra_um_milesimo_por_post_lido(self):
        self.pedir("agora", caminho="api")
        antes = sum(fila.ler(self.pasta)["gasto"].values())
        self.pedir("conferir")
        self.assertAlmostEqual(sum(fila.ler(self.pasta)["gasto"].values()) - antes, 0.002)

    def test_repetido(self):
        ficha = self.conferir_depois_de(lambda: self.x.publicar({"text": "first part", "media": {"media_ids": ["m1"]}}))
        self.assertEqual((ficha["situacao"], ficha["falhas"]), ("nao_sei", ["parte 1 saiu 2 vezes"]))

    def test_parte_que_falta(self):
        self.assertIn("parte 2 não aparece no X", self.conferir_depois_de(self.x.no_ar.pop)["falhas"])

    def test_texto_diferente(self):
        ficha = self.conferir_depois_de(lambda: self.x.no_ar[0].update(text="FIRST part https://t.co/1m"))
        self.assertEqual(ficha["falhas"], ["parte 1 saiu com o texto diferente"])

    def test_sem_imagem(self):
        self.assertEqual(self.conferir_depois_de(lambda: self.x.no_ar[1].pop("attachments"))["falhas"], ["parte 2 saiu sem a imagem"])

    def test_imagem_trocada(self):
        def trocar():
            self.x.no_ar[0]["attachments"], self.x.no_ar[1]["attachments"] = (p["attachments"] for p in self.x.no_ar[1::-1])

        self.assertEqual(len(self.conferir_depois_de(trocar)["falhas"]), 2)

    def test_fora_de_ordem(self):
        ficha = self.conferir_depois_de(lambda: self.x.no_ar[1].pop("referenced_tweets"))
        self.assertEqual(ficha["falhas"], ["parte 2 saiu fora da ordem"])

    def test_leitura_que_falha_nao_afirma_nada(self):
        self.x.falhas["leitura"] = []
        self.pedir("agora", caminho="api")
        self.x.falhas["leitura"] = [500]
        self.assertEqual(self.pedir("conferir")["situacao"], "nao_sei")

    def test_sem_teto_nao_le(self):
        self.pedir("agora", caminho="api")
        lidas = len(self.x.pedidos)
        with mock.patch.object(publicar.Rodada, "sobra", lambda _: 0):
            self.assertEqual(self.pedir("conferir")["falhas"], [conferir.SEM_TETO])
        self.assertEqual(len(self.x.pedidos), lidas)

    def test_duvida_que_saiu_se_resolve_e_nao_repete(self):
        self.x.falhas["post"] = [None, "cai_depois"]
        self.pedir("agora", caminho="api")
        self.assertEqual(self.dados()["saida"]["frase"], "Não sei, confira")
        depois = marcar.agora_no_fuso(self.pasta) + timedelta(minutes=11)
        self.assertEqual(conferir.conferir(self.pasta, "a", self.caminhos(), depois)[0]["situacao"], "conferido")
        self.assertEqual((len(self.enviados()), self.agenda()["estado"]), (2, "publicado"))

    def test_duvida_que_nao_saiu_espera_novo_toque(self):
        with mock.patch.object(self.x, "publicar", lambda _: "0"):
            self.x.falhas["post"] = ["cai_depois"]
            self.pedir("agora", caminho="api")
        self.assertIn("10 minutos", self.pedir("conferir")["falhas"][0])
        depois = marcar.agora_no_fuso(self.pasta) + timedelta(minutes=11)
        self.assertEqual(conferir.conferir(self.pasta, "a", self.caminhos(), depois)[0]["situacao"], "nao_saiu")
        (self.pasta / "LIGADO-api").touch()
        self.relogio(depois + timedelta(minutes=40))
        self.assertEqual((len(self.enviados()), self.agenda()["estado"]), (1, "parado"))

    def test_o_relogio_confere_uma_vez_o_que_saiu(self):
        self.pedir("agora", caminho="api")
        agora = marcar.agora_no_fuso(self.pasta)
        self.assertEqual(conferir.pendentes(self.pasta, self.caminhos(), agora), [])
        self.assertEqual(self.dados()["saida"]["situacao"], "falta")
        conferir.pendentes(self.pasta, self.caminhos(), agora + timedelta(minutes=5))
        self.assertEqual(self.dados()["saida"]["situacao"], "conferido")
        lidas = len(self.x.pedidos)
        conferir.pendentes(self.pasta, self.caminhos(), agora + timedelta(minutes=30))
        self.assertEqual(len(self.x.pedidos), lidas)

    def test_nao_ha_o_que_conferir_no_que_nao_saiu(self):
        self.recusa("ainda não saiu", "conferir")
