import threading
import unittest
from datetime import timedelta
from hashlib import sha256

from scripts.posts_x import api, app, fila, marcar, revisar, saiu, test_toque, texto


class DuranteASubida(test_toque.ComToque):
    def tocar_e(self, acao):
        feito = []

        class Demora(api.Api):
            def _subir(self, *dados):
                if not feito:
                    feito.append(True)
                    linha = threading.Thread(target=acao)
                    linha.start()
                    linha.join(3)
                    feito.append(not linha.is_alive())
                return super()._subir(*dados)

        recado = self.tocar(Demora)
        self.assertEqual(feito, [True, True], "a tela ficou presa esperando a subida")
        return recado

    def conferir_que_segurou(self):
        self.assertEqual(self.no_ar(), [])
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), [])

    def test_tirar_da_agenda_segura(self):
        recado = self.tocar_e(lambda: marcar.tirar(self.pasta, "a"))
        self.assertIn("Não saiu", recado)
        self.conferir_que_segurou()

    def test_comentario_segura(self):
        self.tocar_e(lambda: app.agir(self.pasta, "comentar", {"id": "a", "versao": 1, "comentario": "muda"}))
        self.conferir_que_segurou()

    def test_recusar_no_app_segura(self):
        self.tocar_e(lambda: app.agir(self.pasta, "recusar", {"id": "a", "versao": 1}))
        self.assertEqual(revisar.ler(self.pasta)["posts"][0]["estado"], "recusado")
        self.conferir_que_segurou()

    def test_ja_postei_a_mao_segura(self):
        agora = marcar.agora_no_fuso(self.pasta).isoformat()
        self.tocar_e(lambda: saiu.anotar_na_mao(self.pasta, agora, texto.igual("first part"), None))
        self.conferir_que_segurou()

    def test_caminho_parado_segura(self):
        self.tocar_e((self.pasta / "PARADO-api").touch)
        self.conferir_que_segurou()

    def test_desligar_o_caminho_segura_mesmo_com_o_toque(self):
        (self.pasta / "LIGADO-api").touch()
        self.tocar_e((self.pasta / "LIGADO-api").unlink)
        self.conferir_que_segurou()

    def test_parar_tudo_segura(self):
        self.tocar_e((self.pasta / "PARAR").touch)
        (self.pasta / "PARAR").unlink()
        self.conferir_que_segurou()

    def test_marcar_de_novo_durante_a_subida_nao_sai_duas_vezes(self):
        def de_novo():
            marcar.marcar(self.pasta, {"id": "a", "versao": 1}, marcar.agora_no_fuso(self.pasta), "api")

        self.tocar_e(de_novo)
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=1))
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), ["first part", "second part"])
        self.assertEqual(len(fila.ler(self.pasta)["posts"]), 1)

    def mudar_a_resposta(self, **campos):
        dados = revisar.ler(self.pasta)
        versao = dados["posts"][0]["versoes"][-1]
        versao["resposta"] = versao["resposta"] | campos
        revisar.gravar(self.pasta, dados)
        marcar.marcar(self.pasta, {"id": "a", "versao": 1}, marcar.agora_no_fuso(self.pasta), "api")

    def test_imagem_trocada_com_a_thread_pela_metade_nao_leva_a_antiga(self):
        self.x.falhas["post"] = [None, (403, "no")]
        self.tocar()
        nova = revisar.guardar_imagem(self.pasta, b"\x89PNG nova")
        self.tocar_e(lambda: self.mudar_a_resposta(imagem=nova))
        self.assertEqual(self.no_ar(), ["first part"])
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=1))
        self.assertEqual((self.no_ar(), self.x.imagens[-1]), (["first part", "second part"], sha256(b"\x89PNG nova").hexdigest()))

    def test_texto_trocado_e_marcado_de_novo_so_sai_o_novo(self):
        self.tocar_e(lambda: self.mudar_a_resposta(texto="new second"))
        self.assertEqual(self.no_ar(), [])
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=1))
        self.assertEqual(self.no_ar(), ["first part", "new second"])


if __name__ == "__main__":
    unittest.main()
