import subprocess
import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import marcar, revisar, test_toque, toque

RELOGIO = toque.relogio_ligado


class Recado(test_toque.ComToque):
    def tocar_com_outro_na_frente(self):
        dados = revisar.ler(self.pasta)
        versao = dados["posts"][0]["versoes"][-1] | {"texto": "third", "resposta": None}
        dados["posts"].append(dados["posts"][0] | {"id": "b", "versoes": [versao]})
        revisar.gravar(self.pasta, dados)
        self.tocar()
        return self.tocar(id="b", selo=marcar.selo_da_tela(self.pasta, versao))

    def conferir_relogio_que_falha(self, falha):
        with mock.patch.object(toque, "relogio_ligado", RELOGIO), mock.patch.object(subprocess, "run", side_effect=falha):
            self.assertIn("NÃO SAIU", self.tocar_com_outro_na_frente())
        self.relogio(marcar.agora_no_fuso(self.pasta) + timedelta(minutes=45))
        self.assertEqual(self.no_ar(), ["first part", "second part"])

    def test_relogio_que_nao_responde_nao_deixa_marcado(self):
        self.conferir_relogio_que_falha(subprocess.TimeoutExpired("systemctl", 10))

    def test_maquina_sem_systemctl_nao_deixa_marcado(self):
        self.conferir_relogio_que_falha(FileNotFoundError("systemctl"))

    def test_metade_no_ar_nao_comeca_com_nao_saiu(self):
        self.x.falhas["post"] = [None, (403, "no")]
        recado = self.tocar()
        self.assertTrue(recado.startswith("Saiu pela metade: 1 de 2 no ar"), recado)

    def tocar_e_parar_no_meio(self, relogio):
        def marcar_e_parar(*dados):
            (self.pasta / "PARAR").touch()
            return original(*dados)

        original = marcar.marcar
        with mock.patch.object(marcar, "marcar", marcar_e_parar), mock.patch.object(toque, "relogio_ligado", lambda: relogio):
            return self.tocar()

    def test_botao_de_parar_e_a_causa_que_a_tela_mostra(self):
        for relogio in (True, False):
            with self.subTest(relogio=relogio):
                recado = self.tocar_e_parar_no_meio(relogio)
                self.assertIn("botão de parar", recado)
                self.assertNotIn("30 minutos", recado)
                (self.pasta / "PARAR").unlink()
        self.assertEqual(self.x.pedidos, [])


if __name__ == "__main__":
    unittest.main()
