import unittest

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir.base import FALHA, OK, SEM, Relatorio, indice, limiar_de_fala, mmss, nivel_db


@exige_numpy
class Relatorios(unittest.TestCase):
    def test_trava_sem_problema_passa_e_com_problema_reprova(self):
        r = Relatorio()
        r.trava("som", "volume", [], "ok")
        r.trava("som", "pico", ["alto"], "ok")
        r.sem_medida("som", "salto", "sem lista")
        r.aviso("som", "x", ["a"], "ok")
        self.assertEqual([i["estado"] for i in r.itens], [OK, FALHA, SEM, "aviso"])
        self.assertEqual(r.contagem(), {OK: 1, FALHA: 1, "aviso": 1, SEM: 1})
        self.assertEqual(len(r.falhas()), 1)

    def test_minutos_e_segundos(self):
        self.assertEqual(mmss(75.5), "01:15.50")


@exige_numpy
class Niveis(unittest.TestCase):
    def test_nivel_de_seno_e_limiar_de_fala(self):
        import numpy as np

        t = np.arange(48000) / 48000
        x = (0.1 * np.sin(2 * np.pi * 440 * t)).astype(np.float32)
        db = nivel_db(x)
        self.assertAlmostEqual(float(db.mean()), -23.0, delta=0.3)
        self.assertLess(limiar_de_fala(db), float(db.max()))
        self.assertEqual(indice(0.01), 2)


class Limites(unittest.TestCase):
    def test_toda_chave_de_limites_json_tem_leitor_no_codigo(self):
        import json
        import re
        from pathlib import Path

        pasta = Path(__file__).parent
        codigo = "\n".join(p.read_text(encoding="utf-8") for p in pasta.glob("*.py") if not p.name.startswith("test_"))
        dados = json.loads((pasta / "limites.json").read_text(encoding="utf-8"))
        sem_leitor = [f"{g}.{k}" for g, v in dados.items() for k in v if not re.search(r"""["']""" + re.escape(k) + r"""["']""", codigo)]
        self.assertEqual(sem_leitor, [])
