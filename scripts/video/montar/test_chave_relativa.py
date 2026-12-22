import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import exige_numpy


def _motion(d):
    e = {"d": {"tipo": "texto", "texto": "x"}, "x": 10, "y": 20, "t": 12.0 + d, "dur": 0.3, "fim": 15.0 + d, "pulsos": [13.0 + d], "niveis": [[14.0 + d, 0.5]]}
    return {"nome": "m", "a": 11.0 + d, "b": 16.0 + d, "painel": None, "els": [e]}


def _chave(d, mexe=None):
    from scripts.video.montar.motion_video import chave_do_motion

    m = _motion(d)
    if mexe:
        mexe(m)
    return chave_do_motion(SimpleNamespace(motions=[m]), {"mot": [0], "t": 11.5 + d, "n": 60, "zoom": 1.0})


@exige_numpy
class ChaveRelativa(unittest.TestCase):
    def test_o_mesmo_clipe_mais_cedo_ou_mais_tarde_no_video_tem_a_mesma_chave(self):
        self.assertEqual(_chave(0.0), _chave(7.25))
        self.assertEqual(_chave(0.0), _chave(-3.0001))
        self.assertEqual(_chave(0.0), _chave(0.1))
        self.assertEqual(_chave(0.0), _chave(0.7))

    def test_mudar_o_tempo_de_dentro_do_clipe_muda_a_chave(self):
        base = _chave(0.0)
        for campo in ("t", "fim"):
            self.assertNotEqual(base, _chave(0.0, lambda m, campo=campo: m["els"][0].update({campo: m["els"][0][campo] + 0.1})))
        self.assertNotEqual(base, _chave(0.0, lambda m: m["els"][0]["pulsos"].__setitem__(0, 13.1)))
        self.assertNotEqual(base, _chave(0.0, lambda m: m["els"][0]["niveis"][0].__setitem__(0, 14.1)))
        self.assertNotEqual(base, _chave(0.0, lambda m: m.update(b=16.1)))
        self.assertNotEqual(base, _chave(0.0, lambda m: m.update(a=11.1)))
        self.assertNotEqual(base, _chave(0.0, lambda m: m["els"][0]["d"].update(texto="y")))

    def test_elemento_sem_fim_continua_sem_fim(self):
        from scripts.video.montar import chave_relativa

        self.assertEqual(chave_relativa.elementos([{"t": 5.0, "fim": None, "caixa": [1, 2, 3, 4]}], 2.0), [{"t": 3.0, "fim": None, "caixa": [1, 2, 3, 4]}])

    def test_cobertura_e_mapa_tambem_contam_do_comeco_do_clipe(self):
        from scripts.video.montar import chave_relativa

        c = {"a": 4.0, "b": 9.0, "els": [{"t": 5.0}], "imagem": "m.png"}
        self.assertEqual(chave_relativa.janela(c, 4.0), {"a": 0.0, "b": 5.0, "els": [{"t": 1.0}], "imagem": "m.png"})

    def _p(self, d):
        return {"k": 0, "fonte": "f", "f0": 100, "n": 60, "t": 30.0 + d, "zoom": 1.0, "cob": 0}

    def _P(self, d):
        pd = SimpleNamespace(revelacao=SimpleNamespace(duracao=0.4), mapa=SimpleNamespace(fundo=[0, 0, 0]), zoom=SimpleNamespace(cobertura_z0=1.0, cobertura_avanco=0.1, rodape=0))
        cob = {"a": 29.0 + d, "b": 35.0 + d, "els": [{"t": 31.0 + d}]}
        return SimpleNamespace(trechos=[{"inicio": 1.0, "fim": 9.0}], fontes={"f": SimpleNamespace(video="v.mp4")}, pd=pd, clipes_dir=Path("c"), coberturas=[cob])

    def test_a_chave_do_mapa_nao_muda_com_o_lugar_do_clipe(self):
        from unittest import mock
        from scripts.video.montar import compor

        def chave(d):
            with mock.patch.object(compor, "_geo", return_value={"nota": 1, "dono": None}), mock.patch.object(compor, "_mapa_da_cena", return_value=None), mock.patch.object(compor, "_com_camada", return_value=False), \
                    mock.patch.object(compor, "pintar_de", return_value=[]), mock.patch.object(compor, "_revelados", return_value=[{"t": 31.0 + d, "caixa": [1, 2, 3, 4]}]):
                return compor.chave_do_mapa(self._P(d), self._p(d))

        self.assertEqual(chave(0.0), chave(12.5))

    def test_a_chave_do_clipe_de_mapa_sem_camada_tem_os_15_campos_da_main_e_com_camada_um_a_mais(self):
        import json
        from unittest import mock
        from scripts.video.montar import compor

        def campos(com):
            with mock.patch.object(compor, "_geo", return_value={"nota": 1, "dono": None}), mock.patch.object(compor, "_mapa_da_cena", return_value=None), mock.patch.object(compor, "_com_camada", return_value=com), \
                    mock.patch.object(compor, "pintar_de", return_value=[]), mock.patch.object(compor, "_revelados", return_value=[]), mock.patch.object(compor.json, "dumps", wraps=json.dumps) as dumps:
                compor.chave_do_mapa(self._P(0.0), self._p(0.0))
            return dumps.call_args.args[0]

        self.assertEqual((len(campos(False)), len(campos(True))), (15, 16))

    def test_a_chave_da_cobertura_nao_muda_com_o_lugar_do_clipe(self):
        from scripts.video.montar import filtro

        self.assertEqual(filtro._clipe_de_cobertura(self._P(0.0), self._p(0.0))[0], filtro._clipe_de_cobertura(self._P(12.5), self._p(12.5))[0])


if __name__ == "__main__":
    unittest.main()
