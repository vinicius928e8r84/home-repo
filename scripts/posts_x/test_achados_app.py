import unittest

from scripts.posts_x import app, marcar, revisar, saiu, texto
from scripts.posts_x.test_app import Base


class SemSimOuDuasVezes(Base):
    def agir(self, acao, **pedido):
        return app.agir(self.pasta, acao, {"id": "a", "versao": 1} | pedido)

    def quando(self):
        return {"dia": f"{self.hora:%Y-%m-%d}", "hora": f"{self.hora:%H:%M}"}

    @unittest.expectedFailure
    def test_postado_a_mao_e_editado_nao_sai_de_novo(self):
        saiu.anotar_na_mao(self.pasta, marcar.agora_no_fuso(self.pasta).isoformat(), texto.igual("first part"), None)
        try:
            self.agir("editar", texto="first part fixed", texto2="second part fixed")
            self.agir("agendar", versao=2, **self.quando())
        except revisar.Recusa:
            pass
        self.rodar()
        self.assertEqual(self.enviados(), [])

    @unittest.expectedFailure
    def test_aba_velha_nao_agenda_post_recusado(self):
        self.agir("recusar")
        with self.assertRaises(revisar.Recusa):
            self.agir("agendar", **self.quando())

    @unittest.expectedFailure
    def test_aba_velha_nao_aprova_post_recusado(self):
        self.agir("recusar")
        with self.assertRaises(revisar.Recusa):
            self.agir("aprovar")

    @unittest.expectedFailure
    def test_aprovar_depois_de_comentar_em_outra_pagina_nao_ressuscita_a_agenda(self):
        self.agendar()
        revisar.agir(self.pasta, "comentar", {"id": "a", "versao": 1, "comentario": "muda"})
        self.agir("aprovar")
        self.rodar()
        self.assertEqual(self.enviados(), [])

    @unittest.expectedFailure
    def test_comentario_reenviado_depois_de_queda_tira_da_agenda(self):
        self.agendar()
        pedido = {"comentario": "muda", "uid": "u1"}
        revisar.agir(self.pasta, "comentar", {"id": "a", "versao": 1} | pedido)
        self.agir("comentar", **pedido)
        self.assertIsNone(self.agenda())

    @unittest.expectedFailure
    def test_aprovar_o_que_ja_saiu_nao_oferece_a_mao(self):
        self.agendar()
        self.rodar()
        with self.assertRaises(revisar.Recusa):
            self.agir("aprovar")


if __name__ == "__main__":
    unittest.main()
