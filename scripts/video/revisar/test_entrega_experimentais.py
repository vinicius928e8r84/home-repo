import fcntl
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.revisar import entrega_experimentais as rodada


def conferir_que_grava(estados, codigo=1):
    def fazer(comando, **_):
        saida = Path(comando[comando.index("--saida") + 1])
        saida.write_text(json.dumps({"itens": [{"estado": e} for e in estados]}), encoding="utf-8")
        Path(comando[comando.index("--relatorio") + 1]).write_text("# relatório\n", encoding="utf-8")
        return SimpleNamespace(returncode=codigo)
    return fazer


class PythonDoConferir(unittest.TestCase):
    def comando(self, ambiente, venv):
        with mock.patch.dict(rodada.os.environ, ambiente, clear=True), mock.patch.object(rodada, "VENV_DO_VIDEO", venv):
            return rodada.comando_do_conferir("/x/p.mp4", "/x", "/x/s.json", "/x/r.md")[0]

    def test_escolhe_variavel_depois_venv_depois_o_proprio_python(self):
        with tempfile.TemporaryDirectory() as tmp:
            venv, outro, falta = Path(tmp) / "venv-python", Path(tmp) / "outro-python", Path(tmp) / "falta"
            venv.write_text("")
            outro.write_text("")
            self.assertEqual(self.comando({}, venv), str(venv))
            self.assertEqual(self.comando({"VIDEO_PYTHON": str(outro)}, venv), str(outro))
            self.assertEqual(self.comando({}, falta), rodada.sys.executable)
            self.assertEqual(self.comando({"VIDEO_PYTHON": str(falta)}, falta), rodada.sys.executable)


class RodadaDasExperimentais(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.video = Path(self.tmp.name) / "parte-1-v2.mp4"
        self.pasta = Path(self.tmp.name) / "trabalho" / "parte-1-v2"
        self.avisos = []
        self.addCleanup(self.tmp.cleanup)

    def rodar(self, fazer):
        def executar(comando, **kw):
            return fazer(comando, **kw) if "scripts.video" in comando else SimpleNamespace(returncode=0, stderr="")

        with mock.patch.object(rodada.subprocess, "run", side_effect=executar) as run:
            codigo = rodada.rodar(self.video, self.tmp.name)
        self.avisos = [c.args[0][-1] for c in run.call_args_list if "tell" in c.args[0]]
        return codigo

    def test_grava_o_resultado_o_codigo_e_avisa_o_chief_com_a_contagem(self):
        self.assertEqual(self.rodar(conferir_que_grava(["ok", "falha", "falha"])), 1)
        self.assertEqual(json.loads((self.pasta / "conferir-experimentais.json").read_text())["itens"][1]["estado"], "falha")
        self.assertEqual((self.pasta / "conferir-experimentais.codigo").read_text().strip(), "1")
        self.assertEqual(list(self.pasta.glob("*.andamento")), [])
        self.assertIn("experimentais: 2 falhas de 3", self.avisos[0])

    def test_o_crash_sem_relatorio_tambem_avisa(self):
        self.assertEqual(self.rodar(lambda c, **kw: SimpleNamespace(returncode=2)), 2)
        self.assertIn("caiu com código 2", self.avisos[0])
        self.assertFalse((self.pasta / "conferir-experimentais.json").exists())

    def test_json_da_rodada_anterior_nao_vale_quando_o_conferir_cai(self):
        self.pasta.mkdir(parents=True)
        (self.pasta / "conferir-experimentais.json").write_text(json.dumps({"itens": [{"estado": "ok"}]}), encoding="utf-8")
        self.rodar(lambda c, **kw: SimpleNamespace(returncode=2))
        self.assertIn("caiu com código 2", self.avisos[0])
        self.assertFalse((self.pasta / "conferir-experimentais.json").exists())

    def test_dois_entregar_seguidos_nao_rodam_juntos_e_o_log_so_cresce(self):
        self.pasta.mkdir(parents=True)
        with open(self.pasta / "conferir-experimentais.lock", "w") as trava:
            fcntl.flock(trava, fcntl.LOCK_EX)
            self.assertEqual(self.rodar(conferir_que_grava(["ok"])), 0)
        self.assertIn("já havia uma rodada", self.avisos[0])
        self.assertFalse((self.pasta / "conferir-experimentais.json").exists())
        (self.pasta / "conferir-experimentais.log").write_text("antes\\n", encoding="utf-8")
        self.rodar(conferir_que_grava(["ok"], 0))
        self.assertTrue((self.pasta / "conferir-experimentais.log").read_text().startswith("antes"))


if __name__ == "__main__":
    unittest.main()
