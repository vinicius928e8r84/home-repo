import threading
from unittest import mock

from scripts.posts_x import app, marcas_do_robo, revisar, robo_pc, test_tela_pagina


class RespostaPerdida(Exception):
    pass


class DesfazerNaTela(test_tela_pagina.Tela):
    def marcar_com_resposta_perdida(self):
        self.lembrar("api")
        self.abrir()
        porta, de_verdade = self.servidor.server_port, app.agir
        self.servidor.handle_error = lambda *_: None
        caiu = threading.Event()

        def agir(pasta, acao, pedido, caminhos=None):
            if caiu.is_set():
                raise RespostaPerdida
            resposta = de_verdade(pasta, acao, pedido, caminhos)
            if acao == "agendar":
                caiu.set()
                raise RespostaPerdida
            return resposta

        remendo = mock.patch.object(app, "agir", agir)
        remendo.start()
        self.addCleanup(mock.patch.stopall)
        self.tocar("marcar")
        self.aviso("Guardado aqui")
        self.assertEqual(self.estado_na_fila(), "marcado")
        return porta, remendo

    def test_so_diz_que_nao_sai_depois_que_o_servidor_confirma(self):
        _porta, remendo = self.marcar_com_resposta_perdida()
        self.tocar("desfazer")
        self.aviso("Falta o servidor confirmar")
        self.ve(".recado", "O post pode sair")
        self.assertNotIn("não sai", self.pagina.text_content("#aviso"))
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.cabe("19-desfazer-na-duvida")
        remendo.stop()
        self.pagina.evaluate("dispatchEvent(new Event('online'))")
        self.aviso("Confirmado: fora da agenda, não sai")
        self.assertIsNone(self.estado_na_fila())
        self.assertNotIn("pode sair", self.pagina.text_content(".papel"))

    def test_desfazer_sem_rede_sobrevive_a_fechar_o_app(self):
        porta, remendo = self.marcar_com_resposta_perdida()
        self.desligar()
        self.tocar("desfazer")
        self.aviso("Falta o servidor confirmar")
        remendo.stop()
        self.ligar(porta)
        self.pagina.reload()
        self.aviso("Confirmado: fora da agenda, não sai")
        self.assertIsNone(self.estado_na_fila())

    def test_imagem_nova_sem_rede_nao_vira_erro_solto(self):
        self.abrir()
        self.pagina.evaluate("navigator.serviceWorker.ready")
        self.pagina.reload()
        self.pagina.wait_for_function("navigator.serviceWorker.controller")
        self.desligar()
        caiu = self.pagina.evaluate("fetch('img/nunca-vista.png?s=1').then(r => r.status, () => 'caiu')")
        self.pagina.wait_for_timeout(500)
        self.assertEqual((caiu, self.erros), (504, []))

    def test_parado_so_guarda_o_dia(self):
        self.lembrar("api")
        self.pedir("parar")
        self.abrir()
        self.ve(".marcar", "Só guardar para")
        self.tocar("marcar")
        self.aviso("não sai enquanto estiver parado")
        self.assertEqual(self.estado_na_fila(), "marcado")
        self.assertEqual(self.enviados(), [])


class RoboSemRede(test_tela_pagina.Tela):
    def setUp(self):
        super().setUp()
        (self.pasta / robo_pc.SIMULADO / "postar.py").write_text("", encoding="utf-8")
        (self.pasta / robo_pc.SIMULADO / "partes.py").write_text('print("selo-do-robo []")\n', encoding="utf-8")
        self.lembrar("site")

    def ficha(self):
        return marcas_do_robo.ler(self.pasta).get("a", {})

    def rede(self, ligada):
        self.contexto.set_offline(not ligada)

    def reservar(self):
        self.abrir()
        self.tocar("marcar")
        self.aviso("Reservado: ")
        self.tocar("focar", '[data-id="a"]:visible >> nth=0')
        self.ve(".papel", "Reservado: ")
        return self.ficha()["hora"]

    def mudar_para(self, hora):
        self.tocar("quando")
        self.pagina.fill("#folha input[type=time]", hora)
        self.tocar("marcar", ":visible >> nth=-1")

    def test_marcar_sem_rede_nao_diz_reservado_e_vai_sozinho(self):
        self.abrir()
        self.rede(False)
        self.tocar("marcar")
        self.aviso("Ainda não reservou")
        self.ve(".papel", "Ainda não reservou")
        self.assertNotIn("Reservado", self.pagina.text_content("#app"))
        self.assertEqual(self.ficha(), {})
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.cabe("20-marcar-sem-rede")
        self.rede(True)
        self.aviso("Confirmado pelo servidor")
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.tocar("focar", '[data-id="a"]:visible >> nth=0')
        self.ve(".papel", "Reservado: ")
        self.assertEqual(self.ficha()["fase"], "marcado")

    def test_mudar_hora_sem_rede_mantem_so_a_hora_confirmada(self):
        antes = self.reservar()
        self.rede(False)
        self.mudar_para("23:40")
        self.ve(".papel", "Ainda não mudou a hora")
        self.ve(".papel", "Continua confirmado só")
        self.assertEqual(self.ficha()["hora"], antes)
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.cabe("21-mudar-hora-sem-rede")
        self.rede(True)
        self.aviso("Confirmado pelo servidor")
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.tocar("focar", '[data-id="a"]:visible >> nth=0')
        self.ve(".papel", "23:40, pelo Robô")
        self.assertEqual(self.ficha()["hora"], "23:40")

    def test_cancelar_sem_rede_diz_que_pode_sair_ate_o_servidor_confirmar(self):
        self.reservar()
        self.rede(False)
        self.tocar("tirar", ":visible")
        self.aviso("Ainda não cancelou. O post pode sair.")
        self.ve(".papel", "Ainda não cancelou")
        self.assertNotIn("Cancelado", self.pagina.text_content("#app"))
        self.assertEqual(self.ficha()["fase"], "marcado")
        self.tocar("tentar")
        self.aviso("Ainda sem resposta")
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.cabe("22-cancelar-sem-rede")
        self.rede(True)
        self.aviso("Cancelado. Confirmado")
        self.assertEqual(self.ficha(), {})

    def test_cancelar_enquanto_o_robo_espera_o_pc_nao_diz_cancelado_sem_resposta(self):
        self.reservar()
        marcas = self.pasta / marcas_do_robo.ESTADO
        marcas.write_text(marcas.read_text(encoding="utf-8").replace('"marcado"', '"esperando"'), encoding="utf-8")
        with mock.patch.object(robo_pc, "_vivo", lambda _: True):
            self.abrir()
            self.foto("23-esperando")
            self.rede(False)
            self.tocar("tirar", ":visible")
            self.aviso("Ainda não cancelou. O post pode sair.")
            self.assertNotIn("Cancelado", self.pagina.text_content("#app"))
            self.rede(True)
            self.aviso("Cancelado. Confirmado")
        self.assertEqual(self.ficha(), {})


class LarguraNoPC(test_tela_pagina.Tela):
    def test_nada_passa_da_largura_com_mudou_comprido(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][-1]["mudou"] = "encurtado para caber " * 30
        revisar.gravar(self.pasta, dados)
        self.abrir()
        for largura, altura in ((1366, 768), (1440, 900), (1920, 1080)):
            self.pagina.set_viewport_size({"width": largura, "height": altura})
            self.cabe(f"20-mudou-comprido-{largura}")
