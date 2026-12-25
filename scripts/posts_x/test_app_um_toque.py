import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import app, conectar, fila, marcar, revisar, toque
from scripts.posts_x.test_app import Base, CaiNaSegunda, Morreu


class UmToque(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "LIGADO-api").unlink()
        for alvo, nome, valor in ((conectar, "conectado", "42"), (toque, "relogio_ligado", True)):
            remendo = mock.patch.object(alvo, nome, return_value=valor)
            remendo.start()
            self.addCleanup(remendo.stop)

    def tocar(self, acao, **pedido):
        visto = app.dados(self.pasta)["posts"][0]["selo"]
        caminho = app.toque.publicar.api.Api(lambda: ("42", {}), self.x.base, (self.pasta / "PARAR").exists)
        self.x.agora = marcar.agora_no_fuso(self.pasta)
        return app.agir(self.pasta, acao, {"id": "a", "versao": 1, "selo": visto} | pedido, {"api": caminho})

    def quando(self, hora):
        return {"dia": f"{hora:%Y-%m-%d}", "hora": f"{hora:%H:%M}"}

    def test_um_toque_manda_as_duas_partes_com_as_imagens_uma_vez(self):
        resposta, _aviso = self.tocar("agora")
        self.assertEqual((resposta["publicado"], resposta["aviso"]), (True, ""))
        um, dois = self.enviados()
        self.assertEqual((um["text"], dois["text"]), ("first part", "second part"))
        self.assertIn("reply", dois)
        self.assertEqual(len(self.x.imagens), 2)
        with self.assertRaises(revisar.Recusa):
            self.tocar("agora")
        self.assertEqual(len(self.enviados()), 2)

    def test_hora_marcada_com_o_toque_sai_sozinha_uma_vez(self):
        self.tocar("agendar", **self.quando(self.hora))
        self.rodar(-5)
        self.assertEqual(self.enviados(), [])
        self.rodar()
        self.rodar(10)
        self.assertEqual(len(self.enviados()), 2)

    def test_remarcado_nao_sai_na_hora_velha(self):
        nova = self.hora + timedelta(hours=3)
        self.tocar("agendar", **self.quando(self.hora))
        self.tocar("agendar", **self.quando(nova))
        self.rodar()
        self.assertEqual(self.enviados(), [])
        self.rodar(181)
        self.assertEqual(len(self.enviados()), 2)

    def test_tirado_da_agenda_nao_sai(self):
        self.tocar("agendar", **self.quando(self.hora))
        app.agir(self.pasta, "tirar", {"id": "a"})
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_mais_de_duas_horas_atrasado_nao_sai_e_aparece_para_ele(self):
        self.tocar("agendar", **self.quando(self.hora))
        avisos = self.rodar(121)
        self.assertEqual(self.enviados(), [])
        self.assertIn("precisa de um novo sim", " ".join(avisos))
        self.assertIn("passou 2 h", fila.ler(self.pasta)["posts"][0]["aviso"])

    def test_queda_no_meio_nao_repete_a_primeira_parte(self):
        self.tocar("agendar", **self.quando(self.hora))
        with self.assertRaises(Morreu):
            self.rodar(classe=CaiNaSegunda)
        self.rodar(5)
        self.rodar(10)
        self.assertEqual([p["text"] for p in self.enviados()], ["first part"])
        self.assertEqual(app.dados(self.pasta)["posts"][0]["agenda"]["estado"], "duvida")

    def test_recusa_do_x_aparece_para_ele(self):
        self.x.falhas["post"] = [(403, "no")]
        resposta, _aviso = self.tocar("agora")
        self.assertFalse(resposta["publicado"])
        self.assertIn("403", resposta["aviso"])
        self.assertIn("403", app.dados(self.pasta)["posts"][0]["agenda"]["aviso"])

    def test_sem_resposta_do_x_vira_duvida_e_nao_repete(self):
        self.x.falhas["post"] = ["cai_depois"]
        resposta, _aviso = self.tocar("agora")
        self.assertIn("NÃO SEI", resposta["aviso"])
        with self.assertRaises(revisar.Recusa):
            self.tocar("agora")
        self.assertEqual(len(self.enviados()), 1)

    def test_com_um_post_em_duvida_nada_e_marcado(self):
        estado = fila.ler(self.pasta)
        estado["posts"].append({"id": "velho", "estado": "duvida", "partes": ["x"], "enviados": [], "quando": self.hora.isoformat()})
        fila.gravar(estado, self.pasta)
        self.assertFalse(app.dados(self.pasta)["automatico"]["um_toque"])
        with self.assertRaises(revisar.Recusa):
            self.tocar("agendar", **self.quando(self.hora))

    def test_a_tela_diz_que_o_toque_envia_so_este_post(self):
        self.assertEqual(app.dados(self.pasta)["automatico"]["aviso_do_toque"], toque.SO_ESTE)
        (self.pasta / "PARAR").touch()
        self.assertEqual(app.dados(self.pasta)["automatico"]["aviso_do_toque"], "")

    def ficha(self):
        return app.dados(self.pasta)["posts"][0]["agenda"]

    def test_tela_sabe_se_o_marcado_sai_sozinho(self):
        app.agir(self.pasta, "agendar", {"id": "a", "versao": 1} | self.quando(self.hora))
        self.assertFalse(self.ficha()["sai_sozinho"])
        self.tocar("agendar", **self.quando(self.hora))
        self.assertTrue(self.ficha()["sai_sozinho"])
        (self.pasta / "PARAR").touch()
        self.assertFalse(self.ficha()["sai_sozinho"])

    def test_thread_pela_metade_manda_so_o_que_falta(self):
        self.x.falhas["post"] = [None, (403, "no")]
        resposta, _aviso = self.tocar("agora")
        self.assertIn("PELA METADE", resposta["aviso"])
        self.assertEqual((self.ficha()["no_ar"], self.ficha()["estado"]), (1, "parado"))
        resposta, _aviso = self.tocar("agora")
        self.assertTrue(resposta["publicado"])
        self.assertEqual([p["text"] for p in self.enviados()], ["first part", "second part", "second part"])

    def test_texto_sem_checagem_leva_aviso(self):
        self.assertIn("sem revisão", app.dados(self.pasta)["posts"][0]["aviso_texto"])
        estado = revisar.ler(self.pasta)
        estado["posts"][0]["versoes"][-1]["checado"] = True
        revisar.gravar(self.pasta, estado)
        self.assertEqual(app.dados(self.pasta)["posts"][0]["aviso_texto"], "")

    def test_sem_o_que_ele_viu_nada_e_solto(self):
        app.agir(self.pasta, "agendar", {"id": "a", "versao": 1} | self.quando(self.hora))
        self.rodar()
        self.assertEqual(self.enviados(), [])

    def test_link_de_postar_a_mao_so_no_aprovado_e_fora_da_agenda(self):
        link = lambda: app.dados(self.pasta, "https://h/")["posts"][0]["a_mao"]
        self.assertEqual(link(), "")
        app.agir(self.pasta, "aprovar", {"id": "a", "versao": 1})
        self.assertEqual(link(), "https://h/?post=a")
        self.tocar("agendar", **self.quando(self.hora))
        self.assertEqual(link(), "")

    def test_selo_velho_e_recusado(self):
        with self.assertRaises(revisar.Recusa):
            app.agir(self.pasta, "agora", {"id": "a", "versao": 1, "selo": "outro"})
        self.assertEqual(self.enviados(), [])


if __name__ == "__main__":
    unittest.main()
