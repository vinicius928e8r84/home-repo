import unittest
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def _P(db):
    fonte = SimpleNamespace(db=db)
    return SimpleNamespace(trechos=[{"cena": 1, "fonte": "f", "inicio": 1.0, "fim": 3.0}], fontes={"f": fonte})


@exige_numpy
class CaudaNoPlano(unittest.TestCase):
    def test_mutante_a_cauda_de_fora_reprova_com_o_conserto(self):
        from scripts.video.montar.cauda import regra_cauda, texto_da_cauda
        from scripts.video.conferir.test_ultima_palavra import com_cauda
        viol, ajustes, sem = regra_cauda(_P(com_cauda(25, 30, 200)))
        self.assertEqual((len(viol), sem), (1, []))
        self.assertEqual(ajustes, [{"trecho": 1, "inicio": 1.0, "muda": {"fim": 3.49}}])
        self.assertIn('"muda": {"fim": 3.49}', "\n".join(texto_da_cauda((viol, ajustes, sem))))

    def test_mutante_e_a_mesma_conta_do_conferir(self):
        from scripts.video.conferir import ultima_palavra
        from scripts.video.conferir.test_ultima_palavra import casos
        from scripts.video.montar.cauda import regra_cauda
        for nome, db, fim, esperado in casos():
            P = _P(db)
            P.trechos[0]["fim"] = fim
            self.assertEqual(bool(regra_cauda(P)[0]), esperado == "falha", nome)
            self.assertEqual(regra_cauda(P)[0], ultima_palavra.procurar(P)[0], nome)

    def test_fim_levado_para_depois_da_cauda_passa(self):
        from scripts.video.montar.cauda import regra_cauda
        from scripts.video.conferir.test_ultima_palavra import com_cauda
        P = _P(com_cauda(25, 30, 200))
        P.trechos[0]["fim"] = 3.5
        self.assertEqual(regra_cauda(P), ([], [], []))

    def test_som_nao_preparado_vira_aviso_e_nao_erro(self):
        from scripts.video.montar.cauda import regra_cauda
        class SemSom:
            @property
            def db(self):
                raise OSError("sem som")
        P = _P(None)
        P.fontes["f"] = SemSom()
        viol, ajustes, sem = regra_cauda(P)
        self.assertEqual((viol, ajustes, len(sem)), ([], [], 1))


if __name__ == "__main__":
    unittest.main()
