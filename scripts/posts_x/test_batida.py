import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import agenda, batida, fila, item
from scripts.posts_x.caminho import NaoPublicou
from scripts.posts_x.test_redes import AGORA, MINUTO, ComRedes

SEGUNDO = timedelta(seconds=1)


class Batida(ComRedes):
    def bater(self, ate, desde=0):
        inteiras = []
        for minuto in range(desde, ate + 1):
            if batida.e_hora(self.pasta, AGORA + minuto * MINUTO):
                inteiras.append(minuto)
                self.rodar(minuto)
        return inteiras

    def test_sem_post_na_hora_roda_so_a_cada_cinco_minutos(self):
        self.assertEqual(self.bater(12), [0, 5, 10])

    def test_marcado_sai_no_primeiro_minuto_em_cada_rede(self):
        self.ligar(*item.REDES)
        self.por(*item.REDES, quando=AGORA + 7 * MINUTO)
        self.assertEqual(self.bater(6), [0, 5])
        self.assertEqual([self.no_ar(rede) for rede in item.REDES], [[]] * len(item.REDES))
        self.assertEqual(self.bater(30, desde=7), [7, 12, 17, 22, 27])
        self.assertEqual([len(self.no_ar(rede)) for rede in item.REDES], [1] * len(item.REDES))

    def test_hora_quebrada_espera_menos_de_um_minuto(self):
        self.por("tiktok", quando=AGORA + 90 * SEGUNDO)
        self.assertEqual(self.bater(3), [0, 2])

    def test_sim_dado_depois_da_hora_nao_espera_cinco_minutos(self):
        numero = self.por("tiktok", quando=AGORA - MINUTO, sim=False)
        self.assertEqual(self.bater(1), [0])
        self.votar(f"{numero}: Aprovar", AGORA + 90 * SEGUNDO)
        self.assertEqual(self.bater(4, desde=2), [2])

    def test_rascunho_na_hora_nao_acorda_nada(self):
        self.por("tiktok", quando=AGORA + 2 * MINUTO, sim=False)
        self.assertEqual(self.bater(4), [0])

    def test_subida_que_falha_nao_e_repetida_a_cada_minuto(self):
        self.ligar("youtube")
        self.por("youtube", quando=AGORA + 7 * MINUTO)
        with mock.patch.object(self.redes["youtube"], "subir", side_effect=OSError("caiu")) as subir:
            self.bater(60)
        self.assertLessEqual(subir.call_count, 13)
        self.assertEqual(self.no_ar("youtube"), [])

    def test_recusa_avisa_uma_vez(self):
        self.ligar("tiktok")
        self.por("tiktok", quando=AGORA + 2 * MINUTO)
        avisos = []
        with mock.patch.object(self.redes["tiktok"], "subir", side_effect=NaoPublicou("recusado")):
            for minuto in range(20):
                if batida.e_hora(self.pasta, AGORA + minuto * MINUTO):
                    avisos += self.rodar(minuto)
        self.assertEqual(len([aviso for aviso in avisos if "recusado" in aviso]), 1)

    def test_relogio_que_volta_ou_marca_estragada_roda(self):
        self.bater(0)
        self.assertTrue(batida.e_hora(self.pasta, AGORA - MINUTO))
        (self.pasta / batida.ARQUIVO).write_text("{quebrado")
        self.assertTrue(batida.e_hora(self.pasta, AGORA))

    def test_fila_estragada_nao_avisa_a_cada_minuto(self):
        (self.pasta / "fila.json").write_text("{quebrado")
        self.assertEqual([batida.e_hora(self.pasta, AGORA + minuto * MINUTO) for minuto in range(6)], [True, False, False, False, False, True])


class Comando(ComRedes):
    def publicar(self, *campos):
        with (
            mock.patch.object(fila, "PASTA", self.pasta),
            mock.patch("scripts.posts_x.publicar.rodar", return_value=[]) as rodou,
            mock.patch("scripts.posts_x.conferir.pendentes", return_value=[]),
            mock.patch("scripts.posts_x.redes.rodar", return_value=[]),
        ):
            linha_de_comando.main(["publicar", *campos])
        return rodou.call_count

    def test_so_o_relogio_pula_a_rodada(self):
        self.assertEqual([self.publicar("--relogio"), self.publicar("--relogio"), self.publicar()], [1, 0, 1])

    def test_unidades_batem_a_cada_minuto(self):
        unidades = dict(agenda.unidades())
        self.assertIn("OnCalendar=*-*-* *:*:00\nAccuracySec=1s\n", unidades["posts-x-publicar.timer"])
        self.assertIn("scripts.posts_x publicar --relogio\n", unidades["posts-x-publicar.service"])
        sininho = dict(agenda.unidades(horarios=agenda.SININHO))["posts-x-sininho.service"]
        self.assertIn("scripts.posts_x sininho\n", sininho)


del ComRedes

if __name__ == "__main__":
    unittest.main()
