import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.montar.test_ritmo import _fala


def _P(pd, *trechos):
    falas = [f for _, f in trechos]
    return SimpleNamespace(pd=pd, trab=Path("."), palavras_do=lambda t: falas[t["i"]],
                           trechos=[{"i": i, "cena": 1, "inicio": float(i), "velocidade": v} for i, (v, _) in enumerate(trechos)])


def _pd(sobre=None):
    from scripts.video.montar import padrao
    if sobre is None:
        return padrao.carregar()
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(sobre, f)
    return padrao.carregar(f.name)


V7 = {"ritmo": {"velocidade": 1.15}, "regras": {"aceleracao_mediana": 1.18, "palavras_por_minuto_teto": 200}}


@exige_numpy
class RitmoGlobalDaParte(unittest.TestCase):
    def test_o_padrao_segue_185(self):
        from scripts.video.montar.ritmo import teto_de_palavras
        self.assertEqual(teto_de_palavras(_pd()), 185)

    def test_o_teto_da_parte_deixa_a_fala_passar_de_185_ate_200(self):
        from scripts.video.montar.ritmo import regra_ritmo
        fala = (1.15, _fala(170))
        self.assertEqual(len(regra_ritmo(_P(_pd(), fala))[0]), 1)
        self.assertEqual(regra_ritmo(_P(_pd(V7), fala))[0], [])
        self.assertIn("200", regra_ritmo(_P(_pd(V7), (1.2, _fala(170))))[0][0])

    def test_a_proposta_sobe_ate_o_alvo_do_teto_da_parte(self):
        from scripts.video.montar.ritmo import propor
        antes = propor(_P(_pd(), (1.0, _fala(160))))["trechos"][0]
        depois = propor(_P(_pd(V7), (1.0, _fala(160))))["trechos"][0]
        self.assertLessEqual(antes["ppm_final"], 180)
        self.assertGreater(depois["ppm_final"], 185)
        self.assertLessEqual(depois["ppm_final"], 195)

    def test_a_base_da_parte_e_o_piso_e_desce_so_pelo_teto_dela(self):
        from scripts.video.montar.ritmo import propor
        linha = propor(_P(_pd(V7), (1.0, _fala(180))))["trechos"][0]
        self.assertEqual(linha["proposta"], 1.11)
        self.assertIn("200 palavras", linha["motivo"])


    def test_a_lista_de_cortes_traz_o_ritmo_da_parte_e_a_linha_de_comando_manda(self):
        from scripts.video.montar.parte import Parte
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "parte.json"
            arq.write_text(json.dumps({"saida": "x.mp4", "cenas": {}, "trechos": [], "padrao": V7}), encoding="utf-8")
            sobre = Path(d) / "sobre.json"
            sobre.write_text(json.dumps({"ritmo": {"velocidade": 1.2}}), encoding="utf-8")
            self.assertEqual(Parte(arq, d).pd.regras.palavras_por_minuto_teto, 200)
            self.assertEqual(Parte(arq, d).pd.ritmo.velocidade, 1.15)
            self.assertEqual(Parte(arq, d, sobre).pd.ritmo.velocidade, 1.2)


if __name__ == "__main__":
    unittest.main()
