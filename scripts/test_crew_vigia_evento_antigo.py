import unittest

from scripts.test_crew_vigia import VigiaCase

ANTIGO = dict(kind="firstmate_reply", worker="firstmate", note="nota velha", reply="resposta velha")


class EventoDeTipoQueSaiu(VigiaCase):
    def test_um_firstmate_reply_antigo_passa_pela_volta_sem_acordar_o_chief(self):
        self.add_worker()
        self.add_events([ANTIGO])
        self.assertEqual(self.rodada(), [])
        self.assertEqual(self.rodada(31), [])

    def test_um_firstmate_reply_antigo_cai_no_texto_generico(self):
        self.assertEqual(self.crew.module("crew_vigia").texto(ANTIGO), "firstmate: firstmate_reply")


if __name__ == "__main__":
    unittest.main()
