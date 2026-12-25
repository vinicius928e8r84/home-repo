import unittest
from unittest import mock

from scripts.posts_x import api, fila
from scripts.posts_x.test_publicar import AGORA, Base

VIDEO = b"\x00\x00\x00\x18ftypisom um corte curto"


class Video(Base):
    def mp4(self, conteudo=VIDEO, nome="corte.mp4"):
        arquivo = self.raiz / nome
        arquivo.write_bytes(conteudo)
        return str(arquivo)

    def test_o_corte_aprovado_sobe_inteiro_em_pedacos_e_espera_ficar_pronto(self):
        numero = self.por("um", imagem=self.mp4())
        self.x.processamento = ["pending", "in_progress", "succeeded"]
        with mock.patch.object(api, "PEDACO", 8):
            self.assertEqual(self.rodar(), [])
        self.assertEqual(self.x.videos, [VIDEO])
        indices = [c["segment_index"] for rota, c in self.x.pedidos if rota == "video_pedaco"]
        self.assertEqual(indices, list(range(len(indices))))
        self.assertGreater(len(indices), 1)
        self.assertEqual(sum(rota == "andamento" for rota, _ in self.x.pedidos), 2)
        self.assertEqual(self.x.postados(), [{"text": "um", "media": {"media_ids": ["v1"]}}])
        self.assertEqual(self.post(numero)["estado"], "publicado")

    def test_video_que_o_x_nao_processa_ou_demora_nao_vira_post(self):
        for processamento, motivo in ((["failed"], "processar"), (["pending"] * 40, "a tempo")):
            numero = self.por(motivo, imagem=self.mp4())
            self.x.processamento = processamento
            self.assertIn(motivo, self.rodar()[0])
            self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))

    def test_botao_de_parar_durante_a_subida(self):
        numero = self.por("um", imagem=self.mp4())
        original = self.api._subir_video

        def subir_e_parar(*dados):
            (self.pasta / "PARAR").touch()
            return original(*dados)

        self.api._subir_video = subir_e_parar
        self.assertIn("botão de parar", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "parado"))

    def test_video_trocado_volta_para_aprovacao(self):
        numero = self.por("um", imagem=self.mp4())
        (self.pasta / "anexos" / self.post(numero)["anexo"]).write_bytes(VIDEO + b"!")
        self.assertIn("não é o que foi aprovado", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_arquivo_que_nao_e_o_que_a_extensao_diz_nao_entra(self):
        estado = fila.ler(self.pasta)
        for anexo in (self.mp4(b"nada de video"), self.mp4(VIDEO, "corte.png")):
            pedido = {"partes": ["um"], "anexo": anexo}
            self.assertRaises(ValueError, fila.incluir, estado, pedido, self.pasta, AGORA)


if __name__ == "__main__":
    unittest.main()
