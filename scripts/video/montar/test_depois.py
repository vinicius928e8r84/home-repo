import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import depois


class Depois(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = Path(self.tmp.name) / "depois"
        (self.pasta / "neon").mkdir(parents=True)
        self.p = dict(video="/x/v.mp4", parte="/x/p.json", raiz="/x", pasta=str(self.pasta), repo="/r")

    def test_roda_conferir_e_neon_grava_resultado_e_avisa_tres_vezes(self):
        avisos = []
        with mock.patch.object(depois, "avisar_o_chief", avisos.append), mock.patch.object(depois, "memoria_livre_gib", return_value=9.0), \
                mock.patch.object(depois, "comando_conferir", return_value=["sh", "-c", "exit 3"]), mock.patch.object(depois, "comando_neon", return_value=["true"]):
            self.assertEqual(depois.rodar(self.p), 0)
        self.assertEqual(json.loads((self.pasta / "resultado.json").read_text()), {"conferir": 3, "neon": 0})
        self.assertTrue((self.pasta / "PRONTO").exists())
        self.assertEqual(len(avisos), 3)
        self.assertIn("prontos (conferir saiu 3, Neon saiu 0)", avisos[-1])

    def test_sem_memoria_nao_roda_nada_e_avisa(self):
        avisos = []
        with mock.patch.object(depois, "avisar_o_chief", avisos.append), mock.patch.object(depois, "memoria_livre_gib", return_value=1.0), \
                mock.patch.object(depois, "ESPERA_MAXIMA", 0), mock.patch.object(depois.subprocess, "Popen") as popen:
            self.assertEqual(depois.rodar(self.p), 1)
        popen.assert_not_called()
        self.assertFalse((self.pasta / "PRONTO").exists())
        self.assertIn("não rodaram", avisos[-1])

    def test_disparar_solta_o_runner_no_repo_principal(self):
        raiz = Path(self.tmp.name)
        P = SimpleNamespace(trab=raiz / "trab", saida=raiz / "v.mp4", arq=raiz / "p.json", raiz=raiz)
        with mock.patch.object(depois.subprocess, "Popen") as popen:
            pasta = depois.disparar(P, repo_principal=raiz / "main")
        self.assertEqual(popen.call_args.kwargs["cwd"], raiz / "main")
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual(json.loads((pasta / "pedido.json").read_text())["video"], str(raiz / "v.mp4"))

    def test_neon_leva_o_video_e_a_pasta_no_pedido(self):
        pedido = depois.comando_neon(self.p)[2]
        self.assertIn("/x/v.mp4", pedido)
        self.assertIn(str(self.pasta) + "/neon/notas.json", pedido)


class Ligacao(unittest.TestCase):
    def _montar(self, comando, saiu, depois_ligado):
        from scripts.video.montar import comando as mod
        arq = Path(self.tmp.name) / "p.json"
        arq.write_text("{}")
        with mock.patch.object(mod, "executar", return_value=saiu), mock.patch.object(mod, "exigir_material"), mock.patch.object(mod, "_modulo") as modulo:
            mod.montar(str(arq), comando, (), {"depois": depois_ligado})
        return modulo.return_value.disparar

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_dispara_so_no_tudo_que_deu_certo_e_com_a_flag(self):
        self.assertTrue(self._montar("tudo", 0, True).called)
        self.assertFalse(self._montar("tudo", 1, True).called)
        self.assertFalse(self._montar("tudo", 0, False).called)
        self.assertFalse(self._montar("final", 0, True).called)


if __name__ == "__main__":
    unittest.main()
