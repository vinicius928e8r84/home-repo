import json
import tempfile
import unittest
from pathlib import Path

from scripts.video.revisar import medidas
from scripts.video.revisar.entrada import ErroDeRevisao


def nota(texto, t=10.0, kind="fix", de="v6", box=None):
    return {"kind": kind, "text": texto, "t": t, "de": de, "box": box}


class Tipos(unittest.TestCase):
    def test_cada_nota_ganha_tipo_e_origem(self):
        achado = medidas.anotar([nota("dá pra cortar alguns frames depois de X"), nota("dá pra acelerar essa parte"), nota("a label no lugar errado", box=[0, 0, 1, 1]),
                                 nota("The purple flags", kind="taste"), nota("cortar um pouco", de=None)])
        self.assertEqual([(n["tipo"], n["origem"]) for n in achado],
                         [("folga", "herdada de v6"), ("aceleracao", "herdada de v6"), ("visual", "herdada de v6"), ("gosto", "herdada de v6"), ("folga", "nova")])


class Fechar(unittest.TestCase):
    MEDIDA = {"tipo": "folga", "t": 10.2, "consertada": True, "medida": "pausa 0,11 s, alvo 0,15"}

    def test_so_a_herdada_do_mesmo_tipo_e_perto_fecha_e_cada_medida_fecha_uma(self):
        achado = medidas.anotar([nota("cortar", t=10.0), nota("cortar", t=10.1), nota("cortar", t=30.0), nota("cortar", t=10.0, de=None), nota("acelerar", t=10.0)], [self.MEDIDA])
        self.assertEqual([n["medida"] for n in achado], ["pausa 0,11 s, alvo 0,15", None, None, None, None])
        self.assertEqual(medidas.anotar([nota("acelerar", t=10.0)], [self.MEDIDA])[0]["medida"], None)

    def test_so_a_medida_consertada_entra(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "m.json"
            arquivo.write_text(json.dumps([self.MEDIDA, {**self.MEDIDA, "consertada": False}]), encoding="utf-8")
            self.assertEqual(medidas.ler(arquivo), [self.MEDIDA])
            arquivo.write_text(json.dumps([{"tipo": "folga", "t": 1}]), encoding="utf-8")
            with self.assertRaises(ErroDeRevisao):
                medidas.ler(arquivo)


if __name__ == "__main__":
    unittest.main()
