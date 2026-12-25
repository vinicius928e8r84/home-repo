import threading
from unittest import mock

from scripts.posts_x import app, revisar, test_tela_pagina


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
        self.ve(".recado", "ele ainda pode sair")
        self.assertNotIn("não sai", self.pagina.text_content("#aviso"))
        self.pagina.evaluate("document.querySelector('#aviso').hidden = true")
        self.cabe("19-desfazer-na-duvida")
        remendo.stop()
        self.pagina.evaluate("dispatchEvent(new Event('online'))")
        self.aviso("Confirmado: fora da agenda, não sai")
        self.assertIsNone(self.estado_na_fila())
        self.assertNotIn("ainda pode sair", self.pagina.text_content(".papel"))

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


class LarguraNoPC(test_tela_pagina.Tela):
    def test_nada_passa_da_largura_com_mudou_comprido(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][-1]["mudou"] = "encurtado para caber " * 30
        revisar.gravar(self.pasta, dados)
        self.abrir()
        for largura, altura in ((1366, 768), (1440, 900), (1920, 1080)):
            self.pagina.set_viewport_size({"width": largura, "height": altura})
            self.cabe(f"20-mudou-comprido-{largura}")
