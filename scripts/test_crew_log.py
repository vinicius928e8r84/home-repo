import json
import os
import sys
import tempfile
import unittest

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import crew_log


class CustoTest(unittest.TestCase):
    def test_opus_cobra_entrada_saida_e_cache(self):
        linha = dict(modelo="claude-bridge/claude-opus-5-5", entrada=1_000_000, saida=1_000_000, cache_lido=1_000_000, cache_escrito=1_000_000)
        self.assertEqual(crew_log.custo(linha), 4 + 20 + 0.4 + 5)

    def test_modelo_sem_preco_nao_inventa_custo(self):
        self.assertIsNone(crew_log.custo(dict(modelo="claude-bridge/claude-fable-5-2", entrada=5)))

    def test_astra_e_sonnet(self):
        self.assertEqual(crew_log.custo(dict(modelo="openai-codex/gpt-6.3-astra", saida=1_000_000)), 40)
        self.assertEqual(crew_log.custo(dict(modelo="claude-bridge/claude-sonnet-5-5", entrada=1_000_000)), 3)


class ResumoTest(unittest.TestCase):
    def test_refeitos_ausente_aparece_como_traco(self):
        with tempfile.TemporaryDirectory() as pasta:
            crew_log.ETAPAS = os.path.join(pasta, "e.jsonl")
            with open(crew_log.ETAPAS, "w", encoding="utf-8") as f:
                f.write(json.dumps(dict(etapa="conferir", inicio="2026-12-21T10:00:00", refeitos=None)) + "\n")
            self.assertIn("—", crew_log.por_etapa(None))

    def test_resume_etapas_e_filtra_por_data(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "etapas.jsonl")
            with open(caminho, "w", encoding="utf-8") as f:
                for dia, relogio in (("2026-12-20", 100), ("2026-12-21", 10), ("2026-12-21", 5)):
                    f.write(json.dumps(dict(etapa="montar", inicio=dia + "T10:00:00", relogio_s=relogio, cpu_s=2, pico_filho_mb=300, refeitos=1)) + "\n")
                f.write("lixo\n")
            crew_log.ETAPAS = caminho
            texto = crew_log.por_etapa("2026-12-21")
        self.assertIn("montar", texto)
        self.assertRegex(texto, r"montar\s+2\s+15\s+4\s+300\s+2")


if __name__ == "__main__":
    unittest.main()
