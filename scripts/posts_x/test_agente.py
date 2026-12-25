import base64
import hashlib
import unittest
from datetime import datetime, timedelta
from unittest import mock

from scripts.coletor import guarda
from scripts.posts_x import agente, app, conferir, escolha, fila, marcar, publicar, revisar, saiu
from scripts.posts_x.test_caminhos_e_checks import DoApp


class PcDeMentira:
    def __init__(self, caso):
        self.caso, self.cliques = caso, 0

    def pegar(self):
        return agente.pegar(self.caso.pasta, self.caso.caminhos())

    def clicar(self, ficha, parte=0):
        return agente.clicar(self.caso.pasta, ficha, parte, self.caso.caminhos())

    def postar_no_x(self, parte, responder_a):
        self.cliques += 1
        x = self.caso.caminhos()["api"]
        imagem = base64.b64decode(parte.get("imagem", "")) or None
        return x.publicar(parte["texto"], x.subir(imagem) if imagem else None, responder_a or None)

    def confirmar(self, ficha, numero, parte=0):
        return agente.saiu(self.caso.pasta, ficha, (parte, numero), self.caso.caminhos())

    def tudo(self):
        pego = self.pegar()
        for indice, parte in enumerate(pego.get("partes", [])):
            ordem = self.clicar(pego["ficha"], indice)
            if not ordem["pode"]:
                break
            self.confirmar(pego["ficha"], self.postar_no_x(parte, ordem["responder_a"]), indice)
        return pego


class Agente(DoApp):
    def setUp(self):
        super().setUp()
        self.pc = PcDeMentira(self)

    def depois(self, **quanto):
        agora = marcar.agora_no_fuso(self.pasta) + timedelta(**quanto)
        remendo = mock.patch.object(marcar, "agora_no_fuso", lambda _: agora)
        remendo.start()
        self.addCleanup(remendo.stop)
        self.x.agora = agora
        return agora

    def mandar(self, acao="agora", **mais):
        return self.pedir(acao, caminho="pc", ciente=True, **mais)

    def post(self):
        return fila.ler(self.pasta)["posts"][-1]

    def cliques_pedidos(self):
        return [r["situacao"] for r in fila.ler(self.pasta)["registro"]]

    def test_sem_agente_instalado_o_caminho_nao_existe(self):
        with self.assertRaises(revisar.Recusa):
            self.mandar()
        self.assertEqual(self.x.no_ar, [])

    def test_postar_agora_o_pc_busca_posta_a_thread_e_marca_que_saiu(self):
        self.pc.pegar()
        resposta = self.mandar()
        self.assertEqual((resposta["publicado"], self.x.no_ar), (False, []))
        self.pc.tudo()
        self.assertEqual(self.no_ar(), ["first part", "second part"])
        self.assertEqual((self.post()["estado"], len(saiu.ler(self.pasta))), ("publicado", 2))
        self.assertEqual(self.pc.pegar()["ficha"], "")
        self.assertEqual(app.dados(self.pasta)["posts"][0]["estado"], "postado")

    def test_a_imagem_chega_inteira_com_o_hash(self):
        self.pc.pegar()
        self.mandar()
        parte = self.pc.pegar()["partes"][0]
        self.assertEqual(hashlib.sha256(base64.b64decode(parte["imagem"])).hexdigest(), parte["sha256"])

    def test_a_vps_confere_no_x_o_que_o_pc_disse(self):
        self.pc.pegar()
        self.mandar()
        self.pc.tudo()
        self.depois(minutes=11)
        ficha = conferir.conferir(self.pasta, "a", self.caminhos())[0]
        self.assertEqual(ficha["situacao"], "conferido", ficha)

    def test_pc_desligado_nao_aceita_agora_mas_aceita_agendar(self):
        self.pc.pegar()
        self.depois(minutes=20)
        with self.assertRaises(revisar.Recusa):
            self.mandar()
        quando = marcar.agora_no_fuso(self.pasta) + timedelta(hours=1)
        self.mandar("agendar", dia=f"{quando:%Y-%m-%d}", hora=f"{quando:%H:%M}")
        self.assertEqual(self.post()["estado"], "aprovado")

    def test_pc_desligado_na_hora_vence_em_2_h_e_nada_sai(self):
        self.pc.pegar()
        self.mandar()
        agora = self.depois(hours=3)
        avisos = publicar.rodar(self.pasta, agora, self.caminhos())
        self.assertIn("passou 2 h", " ".join(avisos))
        self.assertEqual((self.pc.pegar()["ficha"], self.x.no_ar), ("", []))

    def test_o_relogio_da_vps_nunca_manda_pela_api_o_que_e_do_pc(self):
        self.pc.pegar()
        self.mandar()
        publicar.rodar(self.pasta, self.depois(minutes=1), self.caminhos())
        self.assertEqual((self.x.no_ar, self.post()["estado"]), ([], "aprovado"))

    def test_pegar_duas_vezes_e_pedir_clique_duas_vezes_nao_repete(self):
        self.pc.pegar()
        self.mandar()
        ficha = self.pc.pegar()["ficha"]
        self.assertEqual(self.pc.pegar()["ficha"], "")
        self.assertTrue(self.pc.clicar(ficha)["pode"])
        self.assertFalse(self.pc.clicar(ficha)["pode"])

    def test_na_segunda_parte_o_clique_tambem_so_e_dado_uma_vez(self):
        self.pc.pegar()
        self.mandar()
        pego = self.pc.pegar()
        self.pc.clicar(pego["ficha"])
        self.pc.confirmar(pego["ficha"], self.pc.postar_no_x(pego["partes"][0], ""))
        self.assertEqual(self.pc.clicar(pego["ficha"], 1)["responder_a"], "1")
        self.assertFalse(self.pc.clicar(pego["ficha"], 1)["pode"])
        self.assertEqual(self.post()["estado"], "enviando")

    def test_outro_caminho_nao_passa_enquanto_o_pc_esta_com_o_post(self):
        self.pc.pegar()
        self.mandar()
        self.pc.pegar()
        publicar.rodar(self.pasta, self.depois(minutes=1), self.caminhos())
        with self.assertRaises(revisar.Recusa):
            self.pedir("agora", caminho="api", ciente=True)
        with self.assertRaises(revisar.Recusa):
            self.pedir("mao", ciente=True)
        with self.assertRaises(revisar.Recusa):
            marcar.tirar(self.pasta, "a")
        self.assertEqual((self.x.no_ar, self.post()["estado"]), ([], "enviando"))

    def test_pc_some_antes_de_clicar_para_sem_duvida(self):
        self.pc.pegar()
        self.mandar()
        ficha = self.pc.pegar()["ficha"]
        publicar.rodar(self.pasta, self.depois(minutes=11), self.caminhos())
        self.assertEqual((self.post()["estado"], self.cliques_pedidos()), ("parado", []))
        self.assertFalse(self.pc.clicar(ficha)["pode"])

    def test_pc_clica_e_a_resposta_se_perde_vira_duvida_e_a_vps_descobre_no_x(self):
        self.pc.pegar()
        self.mandar()
        pego = self.pc.pegar()
        self.pc.clicar(pego["ficha"])
        self.pc.postar_no_x(pego["partes"][0], "")
        publicar.rodar(self.pasta, self.depois(minutes=31), self.caminhos())
        self.assertEqual(self.post()["estado"], "duvida")
        self.assertEqual(self.pc.pegar()["ficha"], "")
        conferir.conferir(self.pasta, "a", self.caminhos())
        self.assertEqual((len(self.x.no_ar), self.post()["enviados"]), (1, ["1"]))
        self.assertEqual(self.post()["estado"], "parado")

    def test_confirmacao_atrasada_resolve_a_duvida_sem_reenviar(self):
        self.pc.pegar()
        self.mandar()
        pego = self.pc.pegar()
        self.pc.clicar(pego["ficha"])
        numero = self.pc.postar_no_x(pego["partes"][0], "")
        publicar.rodar(self.pasta, self.depois(minutes=11), self.caminhos())
        self.assertTrue(self.pc.confirmar(pego["ficha"], numero)["anotado"])
        self.assertTrue(self.pc.confirmar(pego["ficha"], numero)["anotado"])
        self.assertEqual((self.post()["estado"], len(self.x.no_ar), len(saiu.ler(self.pasta))), ("parado", 1, 1))

    def test_parar_tudo_depois_de_pegar_nega_o_clique(self):
        self.pc.pegar()
        self.mandar()
        ficha = self.pc.pegar()["ficha"]
        marcar.parar(self.pasta)
        self.assertFalse(self.pc.clicar(ficha)["pode"])
        self.assertEqual((self.x.no_ar, self.post()["estado"]), ([], "parado"))

    def test_desistir_antes_do_clique_para_e_depois_do_clique_vira_duvida(self):
        self.pc.pegar()
        self.mandar()
        ficha = self.pc.pegar()["ficha"]
        self.pc.clicar(ficha)
        self.assertEqual(agente.desisti(self.pasta, ficha, "tela diferente", self.caminhos())["estado"], "duvida")

    def test_desistir_antes_do_clique_para_sem_duvida(self):
        self.pc.pegar()
        self.mandar()
        ficha = self.pc.pegar()["ficha"]
        self.assertEqual(agente.desisti(self.pasta, ficha, "pediu verificação", self.caminhos())["estado"], "parado")
        self.assertFalse(self.pc.clicar(ficha)["pode"])
        with self.assertRaises(revisar.Recusa):
            self.mandar()
        self.assertEqual(self.pc.pegar()["motivo"], "está parado")

    def test_conferir_no_meio_do_envio_nao_vira_duvida(self):
        self.pc.pegar()
        self.mandar()
        self.pc.pegar()
        conferir.conferir(self.pasta, "a", self.caminhos())
        self.assertEqual(self.post()["estado"], "enviando")

    def test_descartar_antes_de_o_pc_pegar(self):
        self.pc.pegar()
        self.mandar()
        self.assertTrue(marcar.tirar(self.pasta, "a"))
        self.assertEqual((self.pc.pegar()["ficha"], self.x.no_ar), ("", []))

    def pego(self):
        self.pc.pegar()
        self.mandar()
        return self.pc.pegar()

    def test_o_clique_vale_30_s_e_a_ausencia_so_conta_depois_de_30_min(self):
        pego = self.pego()
        antes = datetime.now().astimezone()
        ate = datetime.fromisoformat(self.pc.clicar(pego["ficha"])["clicar_ate"])
        self.assertTrue(timedelta(seconds=25) < ate - antes < timedelta(seconds=40), ate - antes)
        publicar.rodar(self.pasta, self.depois(minutes=11), self.caminhos())
        conferir.conferir(self.pasta, "a", self.caminhos())
        self.assertEqual(self.post()["estado"], "duvida")

    def test_sim_retirado_entre_pegar_e_clicar_nega_o_clique(self):
        pego = self.pego()
        estado = fila.ler(self.pasta)
        estado["posts"][-1]["sim_retirado"] = "Não"
        fila.gravar(estado, self.pasta)
        self.assertFalse(self.pc.clicar(pego["ficha"])["pode"])
        self.assertEqual((self.post()["estado"], self.cliques_pedidos()), ("parado", []))

    def test_postado_direto_no_x_entre_pegar_e_clicar_nega_o_clique(self):
        pego = self.pego()
        self.pc.postar_no_x(pego["partes"][0], "")
        self.assertFalse(self.pc.clicar(pego["ficha"])["pode"])
        self.assertEqual(len(self.x.no_ar), 1)

    def test_parte_errada_nao_ganha_clique(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        self.pc.confirmar(pego["ficha"], self.pc.postar_no_x(pego["partes"][0], ""))
        self.assertFalse(self.pc.clicar(pego["ficha"], 0)["pode"])
        self.assertEqual(self.post()["estado"], "enviando")

    def test_confirmacao_repetida_nao_marca_a_parte_seguinte(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        numero = self.pc.postar_no_x(pego["partes"][0], "")
        self.pc.confirmar(pego["ficha"], numero)
        self.pc.clicar(pego["ficha"], 1)
        self.assertTrue(self.pc.confirmar(pego["ficha"], numero)["anotado"])
        self.assertEqual((self.post()["estado"], self.post()["enviados"]), ("enviando", [numero]))

    def test_confirmacao_depois_de_dado_como_nao_saido_vale_e_avisa(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        publicar.rodar(self.pasta, self.depois(minutes=31), self.caminhos())
        conferir.conferir(self.pasta, "a", self.caminhos())
        resposta = self.pc.confirmar(pego["ficha"], "99")
        self.assertIn("Confira no X", " ".join(resposta["avisos"]))
        self.assertEqual((self.post()["enviados"], len(saiu.ler(self.pasta))), (["99"], 1))

    def test_hora_e_lida_depois_da_tranca(self):
        pego = self.pego()
        real, ordem = guarda.tranca, []

        def tranca(caminho):
            ordem.append(caminho.name)
            return real(caminho)

        def relogio(pasta):
            ordem.append("relogio")
            return datetime.now().astimezone()

        with mock.patch.object(guarda, "tranca", tranca), mock.patch.object(marcar, "agora_no_fuso", relogio):
            self.pc.clicar(pego["ficha"])
        self.assertEqual(ordem[:3], ["rodada", "posts", "relogio"])

    def test_parar_e_religar_solta_o_post_que_o_pc_tinha(self):
        pego = self.pego()
        marcar.parar(self.pasta)
        marcar.soltar(self.pasta)
        self.assertFalse(self.pc.clicar(pego["ficha"])["pode"])
        self.assertEqual(self.post()["estado"], "parado")

    def test_desistir_depois_do_prazo_ainda_desliga_o_caminho(self):
        pego = self.pego()
        self.depois(minutes=11)
        agente.desisti(self.pasta, pego["ficha"], "o X pediu verificação", self.caminhos())
        self.assertTrue((self.pasta / "PARADO-pc").exists())

    def test_parar_tudo_durante_a_leitura_da_conta_nega_o_clique(self):
        pego = self.pego()
        real = publicar.Rodada.ja_na_conta

        def ler_e_parar(rodada, post):
            aviso = real(rodada, post)
            marcar.parar(self.pasta)
            return aviso

        with mock.patch.object(publicar.Rodada, "ja_na_conta", ler_e_parar):
            self.assertFalse(self.pc.clicar(pego["ficha"])["pode"])
        self.assertEqual((self.post()["estado"], self.cliques_pedidos()), ("parado", []))

    def test_parar_com_clique_aberto_nao_deixa_o_resto_da_thread_sair(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        numero = self.pc.postar_no_x(pego["partes"][0], "")
        marcar.parar(self.pasta)
        marcar.soltar(self.pasta)
        self.assertTrue(self.pc.confirmar(pego["ficha"], numero)["anotado"])
        self.assertFalse(self.pc.clicar(pego["ficha"], 1)["pode"])
        self.assertEqual((self.post()["estado"], len(self.x.no_ar)), ("parado", 1))

    def test_thread_retomada_diz_qual_parte_falta(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        self.pc.confirmar(pego["ficha"], self.pc.postar_no_x(pego["partes"][0], ""))
        publicar.rodar(self.pasta, self.depois(minutes=11), self.caminhos())
        self.assertEqual((self.post()["estado"], pego["partes"][1]["parte"]), ("parado", 1))
        self.pc.pegar()
        self.mandar()
        self.assertEqual([p["parte"] for p in self.pc.pegar()["partes"]], [1])

    def test_o_mesmo_id_nas_duas_partes_nao_fecha_a_thread(self):
        pego = self.pego()
        self.pc.clicar(pego["ficha"])
        numero = self.pc.postar_no_x(pego["partes"][0], "")
        self.pc.confirmar(pego["ficha"], numero)
        self.pc.clicar(pego["ficha"], 1)
        self.assertFalse(self.pc.confirmar(pego["ficha"], numero, 1)["anotado"])
        self.assertEqual((self.post()["estado"], self.post()["enviados"]), ("enviando", [numero]))

    def test_texto_trocado_entre_pegar_e_clicar_nega_o_clique(self):
        pego = self.pego()
        estado = fila.ler(self.pasta)
        estado["posts"][-1]["partes"][0] = "another text"
        fila.gravar(estado, self.pasta)
        resposta = self.pc.clicar(pego["ficha"])
        self.assertEqual((resposta["pode"], resposta["motivo"]), (False, "o texto ou o anexo não é o que foi aprovado"))
        self.assertEqual((self.post()["estado"], self.cliques_pedidos()), ("parado", []))

    def test_o_pc_nao_pega_post_marcado_para_a_api(self):
        self.pc.pegar()
        quando = marcar.agora_no_fuso(self.pasta) + timedelta(hours=1)
        self.pedir("agendar", caminho="api", ciente=True, dia=f"{quando:%Y-%m-%d}", hora=f"{quando:%H:%M}")
        self.depois(hours=1, minutes=1)
        self.assertEqual(self.pc.pegar()["ficha"], "")
        self.assertEqual(self.post()["estado"], "aprovado")

    def test_tela_diz_se_o_pc_esta_ligado(self):
        self.pc.pegar()
        pc = next(c for c in escolha.lista(self.pasta) if c["id"] == "pc")
        self.assertTrue(pc["pronto"])
        self.assertEqual(agente.desligado(self.pasta), "")


if __name__ == "__main__":
    unittest.main()
