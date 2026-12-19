import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy

FRASES = (("Every file costs attention.", 2.0), ("An agent pays for each one.", 12.0), ("So depth saves real money.", 22.0))


def _palavras(frases=FRASES):
    return [{"w": w, "s": t + i * 0.4, "e": t + i * 0.4 + 0.3} for frase, t in frases for i, w in enumerate(frase.split())]


def _P(pasta, frases=FRASES, motions=()):
    from scripts.video.montar import padrao
    telas = {"mapa": {"zoom": "dono"}, "camera": {"zoom": "quadro"}}
    ws = _palavras(frases)
    return SimpleNamespace(pd=padrao.carregar(), telas=telas, trechos=[{"i": 0, "cena": 1, "tela": "mapa"}], motions=list(motions), coberturas=[], trab=Path(pasta), palavras_do=lambda t: ws)


def _seg(dur, **mais):
    return {"k": 0, "t": 0.0, "n": int(dur * 30), "f0": 0, "cena": 1, "tela": "mapa", **mais}


def _regra(P, segs):
    from scripts.video.montar import pecas
    with mock.patch.object(pecas, "revelacoes", return_value={}), mock.patch.object(pecas, "plano", return_value=(segs, None)):
        return pecas.regra_pecas(P)


@exige_numpy
class PropostaParaOBuraco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_mutante_o_buraco_traz_uma_etiqueta_por_frase_dita_nele(self):
        P = _P(self.tmp.name)
        viol, linhas = _regra(P, [_seg(30)])
        self.assertEqual(len(viol), 1)
        texto = "\n".join(linhas)
        for frase, _ in FRASES:
            self.assertIn(frase, texto)
        motions = json.loads((Path(self.tmp.name) / "motions-propostos.json").read_text(encoding="utf-8"))
        els = motions[0]["elementos"]
        self.assertEqual([e["na"] for e in els], ["Every file costs", "An agent pays", "So depth saves"])
        self.assertEqual([e["texto"] for e in els], ["Every file costs attention", "An agent pays for each one", "So depth saves real money"])
        self.assertEqual((motions[0]["cena"], len({e["y"] for e in els})), (1, 3))

    def test_a_proposta_passa_no_resolvedor_de_deixas(self):
        from scripts.video.montar import tempo
        P = _P(self.tmp.name)
        _regra(P, [_seg(30)])
        motions = json.loads((Path(self.tmp.name) / "motions-propostos.json").read_text(encoding="utf-8"))
        pal = tempo.palavras_em(P, [_seg(30)])
        for e in motions[0]["elementos"]:
            self.assertIsNotNone(tempo.deixa(pal, 1, e["na"]))

    def test_mutante_sem_buraco_nao_propoe_nada(self):
        viol, linhas = _regra(_P(self.tmp.name), [_seg(8)])
        self.assertEqual(viol, [])
        self.assertFalse((Path(self.tmp.name) / "motions-propostos.json").exists())
        self.assertFalse(any("Proposta" in x for x in linhas))

    def test_buraco_no_meio_so_traz_as_frases_dele(self):
        from scripts.video.montar.proposta_motion import frases_do_buraco
        P = _P(self.tmp.name)
        achadas = frases_do_buraco(P, [_seg(30)], 1, (11.0, 21.0))
        self.assertEqual([" ".join(w["w"] for w in f) for f in achadas], ["An agent pays for each one."])


def _proposto(pasta):
    return json.loads((Path(pasta) / "motions-propostos.json").read_text(encoding="utf-8"))


def _resolvido(P, segs, motion):
    from scripts.video.montar import motion_plano, tempo
    contexto = (tempo.palavras_em(P, segs), tempo.inicio_das_cenas(segs), tempo.fim_das_cenas(segs, 30), segs)
    return motion_plano.resolver(P, motion, contexto)


NUMEROS = tuple((f"Frase numero {i} fala aqui.", 2.0 + 3.0 * i) for i in range(30))


LARGAS = tuple((f, 2.0 + 3.0 * i) for i, f in enumerate(("And the implementation is everything else.", "Short one here.", "Wonderful extraordinarily implementation internationalization misconfiguration everything.", "Ok then it is done.")))


@exige_numpy
class PropostaDentroDoQuadro(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def _limites(self, P, els):
        from scripts.video.montar import motion
        m, quadro = 90, P.pd.quadro
        for e in els:
            largura, alto = motion.etiqueta(e["texto"], e["cor"]).size
            self.assertGreaterEqual(e["x"], m, e["texto"])
            self.assertGreaterEqual(e["y"], m, e["texto"])
            self.assertLessEqual(e["x"] + largura, quadro.largura - m, e["texto"])
            self.assertLessEqual(e["y"] + alto, quadro.altura - m, e["texto"])

    def test_mutante_nenhuma_etiqueta_sai_do_quadro_nem_encosta_na_borda(self):
        P = _P(self.tmp.name, NUMEROS)
        _regra(P, [_seg(100)])
        els = _proposto(self.tmp.name)[0]["elementos"]
        self.assertEqual(len(els), 30)
        self._limites(P, els)

    def test_mutante_etiqueta_larga_usa_a_largura_medida_e_fica_dentro_dos_dois_eixos(self):
        P = _P(self.tmp.name, LARGAS)
        _regra(P, [_seg(100)])
        els = _proposto(self.tmp.name)[0]["elementos"]
        self.assertEqual(len(els), len(LARGAS))
        self._limites(P, els)
        self.assertGreater(len({e["x"] for e in els}), 1)
        self.assertLess(min(e["x"] for e in els), 1300)

    def test_mutante_etiqueta_mais_larga_que_o_quadro_para_na_margem_esquerda(self):
        from scripts.video.montar.proposta_motion import _x_da_etiqueta
        P = _P(self.tmp.name)
        self.assertEqual((_x_da_etiqueta(P, 100), _x_da_etiqueta(P, 641), _x_da_etiqueta(P, 1800)), (1300, 1189, 90))

    def test_a_etiqueta_curta_fica_na_coluna_de_1300(self):
        P = _P(self.tmp.name)
        _regra(P, [_seg(30)])
        self.assertEqual({e["x"] for e in _proposto(self.tmp.name)[0]["elementos"]}, {1300})

    def test_as_etiquetas_que_voltam_ao_topo_da_coluna_saem_antes_de_a_nova_chegar(self):
        from scripts.video.montar.proposta_motion import linhas_da_coluna
        P = _P(self.tmp.name, NUMEROS)
        _regra(P, [_seg(100)])
        els = _proposto(self.tmp.name)[0]["elementos"]
        n = linhas_da_coluna(P)
        self.assertGreater(len(els), n)
        for i, e in enumerate(els):
            if i + n < len(els):
                self.assertEqual(e["sai"], {"na": els[i + n]["na"]})
                self.assertEqual(els[i + n]["y"], e["y"])
            else:
                self.assertNotIn("sai", e)

    def test_poucas_etiquetas_ficam_na_coluna_sem_sair(self):
        P = _P(self.tmp.name)
        _regra(P, [_seg(30)])
        self.assertTrue(all("sai" not in e for e in _proposto(self.tmp.name)[0]["elementos"]))


CURTA = (("Every file costs attention.", 2.0), ("An agent pays for each one.", 12.0), ("Done for now.", 22.0))


@exige_numpy
class PropostaQueFechaNumaPassada(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_mutante_a_ultima_etiqueta_fica_o_minimo_mesmo_com_frase_curta(self):
        from scripts.video.montar import pecas
        P = _P(self.tmp.name, CURTA)
        segs = [_seg(30)]
        _regra(P, segs)
        proposto = _proposto(self.tmp.name)[0]
        self.assertGreater(proposto["ate"].get("depois", 0), 0)
        P.motions = [_resolvido(P, segs, proposto)]
        self.assertEqual(pecas.ultimas_pecas(P), [])

    def test_mutante_sem_o_depois_a_ultima_etiqueta_reprova(self):
        from scripts.video.montar import pecas
        P = _P(self.tmp.name, CURTA)
        segs = [_seg(30)]
        _regra(P, segs)
        proposto = _proposto(self.tmp.name)[0]
        proposto["ate"].pop("depois")
        P.motions = [_resolvido(P, segs, proposto)]
        self.assertEqual(len(pecas.ultimas_pecas(P)), 1)

    def test_todos_os_buracos_do_mesmo_trecho_de_mapa_entram_na_primeira_passada(self):
        P = _P(self.tmp.name, FRASES + (("Late line one here.", 32.0), ("Late line two here.", 42.0)), motions=[{"nome": "feito", "painel": None, "a": 29.0, "b": 32.0, "els": [{"t": 29.5, "fim": 32.0, "pulsos": [], "niveis": [], "d": {}}]}])
        viol, _ = _regra(P, [_seg(60, mot=[0])])
        self.assertEqual(len(viol), 2)
        motions = _proposto(self.tmp.name)
        self.assertEqual(len(motions), 2)
        self.assertEqual(len({m["nome"] for m in motions}), 2)

    def test_a_proposta_depois_de_colada_nao_deixa_buraco_nem_ultima_peca_curta(self):
        P = _P(self.tmp.name, CURTA)
        segs = [_seg(30)]
        _regra(P, segs)
        P.motions = [_resolvido(P, segs, _proposto(self.tmp.name)[0])]
        self.assertEqual(_regra(P, [_seg(30, mot=[0])])[0], [])


if __name__ == "__main__":
    unittest.main()
