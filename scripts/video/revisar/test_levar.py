import json
import tempfile
import unittest
from pathlib import Path

from scripts.video.revisar import ia, levar, notas, notas_md
from scripts.video.revisar.entrada import ErroDeRevisao

LISTA_VELHA = "| 1 | 1 | `/o/a.mp4` | 00:10.00 – 00:20.00 | 00:00.00 | mapa | 100% | `.` | a |\n| 2 | 1 | `/o/a.mp4` | 00:30.00 – 00:36.00 | 00:10.00 | mapa | 100% | `.` | b |\n"
LISTA_NOVA = "| 1 | 1 | `/o/a.mp4` | 00:30.00 – 00:36.00 | 00:00.00 | mapa | 100% | `.` | b |\n"


def listas(pasta, velha=LISTA_VELHA, nova=LISTA_NOVA):
    (Path(pasta) / "v1-lista-de-cortes.md").write_text(velha, encoding="utf-8")
    (Path(pasta) / "v2-lista-de-cortes.md").write_text(nova, encoding="utf-8")
    return levar.lista_de(Path(pasta) / "v1.mp4", 16), levar.lista_de(Path(pasta) / "v2.mp4", 6)


def nota(t, **extra):
    return {"t": t, "end": None, "words": None, "text": "x", "kind": "fix", **extra}


class Levar(unittest.TestCase):
    def test_a_nota_vai_para_a_mesma_fala_na_versao_nova(self):
        with tempfile.TemporaryDirectory() as pasta:
            antes, nova = listas(pasta)
            colocadas, sem = levar.levar([nota(12.5, end=13, words={"start": 12, "end": 13, "text": "oi"}), nota(2), nota(None)], antes, nova, "v1")
        self.assertEqual(sem[0]["t"], 2)
        self.assertEqual([(n["t"], n.get("antes"), n["de"], n.get("video")) for n in colocadas], [(2.5, 12.5, "v1", "new"), (None, None, "v1", None)])
        self.assertEqual((colocadas[0]["end"], colocadas[0]["words"]), (3, {"start": 2, "end": 3, "text": "oi"}))

    def test_trecho_cortado_na_versao_nova_vai_para_a_lista_a_parte(self):
        with tempfile.TemporaryDirectory() as pasta:
            antes, nova = listas(pasta)
            colocadas, sem = levar.levar([nota(5), nota(12.5, words={"start": 5, "end": 6, "text": "z"})], antes, nova, "v1")
        self.assertEqual([n["t"] for n in sem], [5])
        self.assertEqual((len(colocadas), colocadas[0]["words"]), (1, None))

    def test_velocidade_do_trecho_vem_do_entra_em_seguinte(self):
        with tempfile.TemporaryDirectory() as pasta:
            antes, _ = listas(pasta, "| 1 | 1 | `/o/a.mp4` | 00:10.00 – 00:20.00 | 00:00.00 | m | 1 | `.` | a |\n| 2 | 1 | `/o/a.mp4` | 00:30.00 – 00:36.00 | 00:08.00 | m | 1 | `.` | b |\n")
        self.assertAlmostEqual(antes[0]["vel"], 1.25)
        self.assertEqual(levar.na_fonte(4, antes), ("/o/a.mp4", 15))

    def test_sem_lista_de_cortes_recusa_dizendo_o_comando(self):
        with tempfile.TemporaryDirectory() as pasta, self.assertRaisesRegex(ErroDeRevisao, "montar <parte.json> lista"):
            levar.lista_de(Path(pasta) / "v1.mp4", 10)


class Horas(unittest.TestCase):
    def test_centesimos_do_texto_exportado_nao_viram_texto(self):
        lida = notas_md.do_markdown("1. 0:04.65 (frame 139) · TASTE · Aqui termino.\n   on v6.mp4 · carried from v6, kept as still wrong\n2. 0:01.00 (frame 30) · FIX · 00 (frame 30) · FIX · larga\n```json\n  {\"a\": 1}\n```\n")
        self.assertEqual([(n["t"], n["kind"], n["text"]) for n in lida], [(4.65, "taste", "Aqui termino."), (1.0, "fix", "larga")])


class NotasDaIa(unittest.TestCase):
    def test_entram_as_20_mais_graves_em_ordem_de_tempo_marcadas_ia(self):
        brutas = [{"t": f"00:{n:02d}.5", "o_que": f"n{n}", "conserto": "c", "gravidade": "baixa" if n < 10 else "alta", "tipo": "audio"} for n in range(30)]
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "n.json"
            arquivo.write_text(json.dumps(brutas), encoding="utf-8")
            lidas = ia.ler(arquivo, 100)
        self.assertEqual(len(lidas), 20)
        self.assertEqual([n["t"] for n in lidas][:2], [10.5, 11.5])
        self.assertTrue(all(n["ia"] and n["veredito"] is None and n["kind"] == "fix" for n in lidas))
        self.assertEqual(lidas[0]["text"], "[audio, alta] n10 Fix: c")

    def test_hora_que_nao_e_minuto_segundo_recusa(self):
        with self.assertRaises(ErroDeRevisao):
            ia.segundos("depois")
        self.assertEqual(ia.segundos("01:02:03.5"), 3723.5)

    def test_notas_normais_guardam_veredito_e_antes(self):
        [pronta] = notas.conferir([{"t": 3, "kind": "fix", "text": "x", "veredito": "errado", "antes": 9, "de": "v1"}], 10)
        self.assertEqual((pronta["veredito"], pronta["antes"], pronta["ia"]), ("errado", 9, False))


if __name__ == "__main__":
    unittest.main()
