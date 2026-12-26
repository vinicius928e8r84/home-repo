import contextlib
import io
import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.revisar import neon
from scripts.video.revisar.entrada import ErroDeRevisao

AGY_FALSO = """#!/bin/sh
printf '%s' "$2" > "$(dirname "$0")/pedido.txt"
printf '[{"t":"00:03.0","o_que":"x","conserto":"y","gravidade":"alta","tipo":"visual"}]' > "$NOTAS"
"""


class Janelas(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())

    def escrever(self, nome, dados):
        caminho = self.pasta / nome
        caminho.write_text(json.dumps(dados), encoding="utf-8")
        return caminho

    def test_margem_de_2s_junta_o_que_se_toca_e_corta_nas_pontas(self):
        arquivo = self.escrever("m.json", [{"t0": 30, "t1": 31}, {"t0": 5, "t1": 6}, {"t0": 8, "t1": 9}, {"t0": 58, "t1": 59.5}])
        self.assertEqual(neon.janelas_de(arquivo, 60), [(3, 11), (28, 33), (56, 60)])

    def test_lista_torta_e_recusada(self):
        with self.assertRaises(ErroDeRevisao):
            neon.janelas_de(self.escrever("m.json", [{"t0": 1}]), 60)

    def test_lista_vazia_nao_tem_janela_e_janela_depois_do_fim_e_erro(self):
        self.assertEqual(neon.janelas_de(self.escrever("v.json", []), 60), [])
        with self.assertRaises(ErroDeRevisao):
            neon.janelas_de(self.escrever("f.json", [{"t0": 70, "t1": 80}]), 60)

    def test_borda_da_janela_entra_no_filtro_das_notas(self):
        notas = self.escrever("n.json", [{"t": "00:03.0", "o_que": "a"}, {"t": "00:11.0", "o_que": "b"}, {"t": "00:11.1", "o_que": "c"}])
        self.assertEqual([n["o_que"] for n in neon.notas_das_janelas(notas, [(3, 11)])], ["a", "b"])

    def test_so_as_notas_das_janelas_vao_no_pedido(self):
        notas = self.escrever("n.json", [{"t": "00:05.0", "o_que": "dentro"}, {"t": "01:00.0", "o_que": "fora"}])
        self.assertEqual([n["o_que"] for n in neon.notas_das_janelas(notas, [(3, 11)])], ["dentro"])
        self.assertEqual(neon.notas_das_janelas(None, [(3, 11)]), [])

    def test_pedido_do_delta_traz_trechos_notas_e_o_que_mudou(self):
        texto = neon.pedido(neon.Rodada("v2.mp4", "out", roteiro="r.json", o_que_mudou="a legenda subiu"), [(3, 11)], ["t/trecho-01.mp4"], [{"t": "00:05.0"}])
        for esperado in ("t/trecho-01.mp4 = 3.0–11.0 s", "a legenda subiu", '"00:05.0"', "não comente fora desses trechos", "r.json"):
            self.assertIn(esperado, texto)
        self.assertNotIn("segundo passe", neon.pedido(neon.Rodada("v1.mp4", "out")))


@unittest.skipUnless(subprocess.run(["which", "ffmpeg"], capture_output=True, check=False).returncode == 0, "sem ffmpeg")
class DeVerdade(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(tempfile.mkdtemp())
        casas = tuple(str(self.pasta / nome) for nome in ("conta1", "conta2"))
        self.enterContext(mock.patch.object(neon.agy_contas, "CONTAS", casas))
        self.enterContext(mock.patch.dict(os.environ, CREW_STATE_DIR=str(self.pasta)))
        binario = Path(casas[0], "bin", "agy")
        binario.parent.mkdir(parents=True)
        binario.touch()
        self.video = self.pasta / "v.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=12:s=160x90:r=10", "-f", "lavfi", "-i", "sine=d=12", "-g", "10", "-shortest", str(self.video)], check=True)

    def test_corte_copy_dura_a_janela(self):
        (trecho,) = neon.cortar(self.video, [(3, 8)], self.pasta / "t")
        duracao = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(trecho)], capture_output=True, text=True, check=False).stdout)
        self.assertAlmostEqual(duracao, 5, delta=1.1)

    def test_rodar_corta_chama_o_agy_e_confere_as_notas(self):
        agy = self.pasta / "h" / "bin" / "agy"
        agy.parent.mkdir(parents=True)
        agy.write_text(AGY_FALSO, encoding="utf-8")
        agy.chmod(agy.stat().st_mode | stat.S_IXUSR)
        janelas = self.pasta / "m.json"
        janelas.write_text('[{"t0": 5, "t1": 6}]', encoding="utf-8")
        pasta = self.pasta / "out"
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "h"), "NOTAS": str(pasta / "notas.json")}):
            saida = neon.rodar(neon.Rodada(self.video, pasta, mudou_json=janelas, o_que_mudou="x"))
        self.assertEqual(json.loads(saida.read_text())[0]["gravidade"], "alta")
        self.assertTrue((pasta / "trechos" / "trecho-01.mp4").is_file())
        self.assertIn("trecho-01.mp4", (agy.parent / "pedido.txt").read_text())

    def falso(self, corpo=AGY_FALSO):
        agy = self.pasta / "h" / "bin" / "agy"
        agy.parent.mkdir(parents=True)
        agy.write_text(corpo, encoding="utf-8")
        agy.chmod(agy.stat().st_mode | stat.S_IXUSR)
        return agy

    def test_mudou_vazio_nao_vira_revisao_do_video_inteiro(self):
        agy = self.falso()
        vazio = self.pasta / "m.json"
        vazio.write_text("[]", encoding="utf-8")
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "h")}):
            self.assertIsNone(neon.rodar(neon.Rodada(self.video, self.pasta / "out", mudou_json=vazio)))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(neon.main([str(self.video), "--pasta", str(self.pasta / "out"), "--mudou", str(vazio)]), 0)
        self.assertFalse((agy.parent / "pedido.txt").exists())

    def test_agy_home_sem_binario_e_erro_claro_e_rc_velho_some(self):
        (self.pasta / "out").mkdir()
        (self.pasta / "out" / ".rc").write_text("rc=0\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "nada")}), self.assertRaisesRegex(ErroDeRevisao, "nada/bin/agy"):
            neon.rodar(neon.Rodada(self.video, self.pasta / "out"))
        self.assertFalse((self.pasta / "out" / ".rc").exists())

    def test_sem_notas_gravadas_e_erro(self):
        agy = self.pasta / "h" / "bin" / "agy"
        agy.parent.mkdir(parents=True)
        agy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        agy.chmod(agy.stat().st_mode | stat.S_IXUSR)
        with mock.patch.dict(os.environ, {"AGY_HOME": str(self.pasta / "h")}), self.assertRaises(ErroDeRevisao):
            neon.rodar(neon.Rodada(self.video, self.pasta / "out"))


class Orfao(unittest.TestCase):
    def setUp(self):
        self.args = mock.Mock(congelar=False, prosodia=None, neon="pasta", video="v.mp4")

    def comando(self, dispara, resultado):
        from scripts.video.conferir import entradas, uso

        dormindo = subprocess.Popen(["sleep", "60"], start_new_session=True)
        self.addCleanup(dormindo.wait)
        self.addCleanup(dormindo.kill)
        with mock.patch.object(entradas, "completar"), mock.patch.object(uso, "erro_dos_pedidos", return_value=None), mock.patch.object(uso, "opcoes_do", return_value=mock.Mock(fase="")), \
                mock.patch.object(neon, "disparar", return_value=dormindo) as disparo, mock.patch.object(uso, "conferir_e_relatar", **resultado):
            try:
                uso.comando(self.args, lambda *_: None)
            except KeyboardInterrupt:
                pass
        return dormindo, disparo

    def test_ctrl_c_no_conferir_mata_o_neon(self):
        dormindo, disparo = self.comando(True, {"side_effect": KeyboardInterrupt})
        disparo.assert_called_once()
        self.assertIsNotNone(dormindo.poll())

    def test_conferir_que_falha_com_erro_mata_o_neon(self):
        dormindo, _ = self.comando(True, {"return_value": 2})
        self.assertIsNotNone(dormindo.poll())

    def test_sem_a_flag_o_neon_nao_dispara(self):
        self.args.neon = None
        _, disparo = self.comando(False, {"return_value": 0})
        disparo.assert_not_called()

    def test_com_o_conferir_ok_o_neon_e_esperado_e_o_codigo_das_checagens_fica(self):
        from scripts.video.conferir import uso

        dormindo = subprocess.Popen(["true"])
        saidas = []
        uso.terminar_neon(dormindo, "pasta", lambda texto, *_: saidas.append(texto), True)
        self.assertIn("código 0", saidas[0])


if __name__ == "__main__":
    unittest.main()
