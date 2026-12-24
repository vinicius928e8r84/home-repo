import json
import os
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
        casas = tuple(str(Path(self.tmp.name) / nome) for nome in ("conta1", "conta2"))
        self.enterContext(mock.patch.object(depois.agy_contas, "CONTAS", casas))
        self.enterContext(mock.patch.dict(os.environ, CREW_STATE_DIR=self.tmp.name, DEPOIS_NEON="", DEPOIS_HOME_NEON=""))
        self.pasta = Path(self.tmp.name) / "depois"
        (self.pasta / "neon").mkdir(parents=True)
        self.p = dict(video="/x/v.mp4", parte="/x/p.json", raiz="/x", pasta=str(self.pasta), repo="/r")

    def test_roda_conferir_e_neon_grava_resultado_e_avisa_tres_vezes(self):
        avisos = []
        with mock.patch.object(depois, "avisar_o_chief", avisos.append), mock.patch.object(depois, "memoria_livre_gib", return_value=9.0), \
                mock.patch.object(depois, "comando_conferir", return_value=["sh", "-c", "exit 3"]), mock.patch.object(depois, "comando_neon", return_value=["true"]):
            self.assertEqual(depois.rodar(self.p), 0)
        self.assertEqual(json.loads((self.pasta / "resultado.json").read_text()), {"conferir": 3, "neon": 0, "video": "/x/v.mp4", "marca": None})
        self.assertTrue((self.pasta / "PRONTO").exists())
        self.assertEqual(len(avisos), 3)
        self.assertIn("prontos (conferir saiu 3, Neon saiu 0)", avisos[-1])

    def test_depois_home_neon_fixa_a_segunda_conta_mesmo_sem_cota(self):
        casa = depois.agy_contas.CONTAS[1]

        def iniciar(comando, **opcoes):
            self.assertEqual(opcoes["env"]["HOME"], casa)
            opcoes["stdout"].write("AGY_ERROR: 429 Resets in 1h")
            return SimpleNamespace(wait=lambda: 3)

        with mock.patch.dict(os.environ, DEPOIS_HOME_NEON=casa), mock.patch.object(depois, "avisar_o_chief") as aviso, \
                mock.patch.object(depois, "iniciar", side_effect=iniciar) as processo:
            self.assertEqual(depois.rodar_neon(self.p), 3)
        processo.assert_called_once()
        self.assertIn("conta fixada", aviso.call_args.args[0])

    def test_conferir_e_neon_iniciam_antes_de_esperar_qualquer_um(self):
        iniciados = []

        def esperar():
            self.assertEqual(set(iniciados), {"conferir", "neon"})
            return 0

        def iniciar(comando, **opcoes):
            iniciados.append(comando[0])
            return SimpleNamespace(wait=esperar)

        with mock.patch.object(depois, "avisar_o_chief"), mock.patch.object(depois, "esperar_memoria", return_value=True), \
                mock.patch.object(depois, "comando_conferir", return_value=["conferir"]), mock.patch.object(depois, "comando_neon", return_value=["neon"]), \
                mock.patch.object(depois, "iniciar", side_effect=iniciar):
            self.assertEqual(depois.passo(self.p), 0)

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
        (raiz / "v.mp4").write_bytes(b"x")
        P = SimpleNamespace(trab=raiz / "trab", saida=raiz / "v.mp4", arq=raiz / "p.json", raiz=raiz)
        with mock.patch.object(depois.subprocess, "Popen") as popen:
            pasta = depois.disparar(P, repo_principal=raiz / "main")
        self.assertEqual(popen.call_args.kwargs["cwd"], raiz / "main")
        self.assertTrue(popen.call_args.kwargs["start_new_session"])
        self.assertEqual(json.loads((pasta / "pedido.json").read_text())["video"], str(raiz / "v.mp4"))

    def test_neon_que_nao_existe_nao_derruba_o_runner_e_o_conferir_termina(self):
        avisos = []
        with mock.patch.object(depois, "avisar_o_chief", avisos.append), mock.patch.object(depois, "memoria_livre_gib", return_value=9.0), \
                mock.patch.object(depois, "comando_conferir", return_value=["true"]), mock.patch.object(depois, "comando_neon", return_value=["/nao-existe-neon"]):
            self.assertEqual(depois.rodar(self.p), 0)
        self.assertEqual(json.loads((self.pasta / "resultado.json").read_text())["neon"], 127)
        self.assertIn("Neon saiu 127", avisos[-1])

    def test_segundo_runner_na_mesma_pasta_nao_roda_nada(self):
        trava = depois.travar(self.pasta)
        with mock.patch.object(depois.subprocess, "Popen") as popen, mock.patch.object(depois, "avisar_o_chief") as aviso:
            self.assertEqual(depois.rodar(self.p), 2)
            (self.pasta.parent / "v.mp4").write_bytes(b"x")
            P = SimpleNamespace(trab=self.pasta.parent, saida=self.pasta.parent / "v.mp4", arq=Path("/x/p.json"), raiz=Path("/x"))
            depois.disparar(P, repo_principal="/r")
        popen.assert_not_called()
        aviso.assert_not_called()
        trava.close()

    def test_video_novo_durante_o_conferir_e_conferido_de_novo_e_o_resultado_diz_qual(self):
        self.p["marca"] = "1:1"
        conferidos = []

        def comando(p):
            conferidos.append(p["video"])
            if len(conferidos) == 1:
                novo = dict(self.p, video="/x/novo.mp4", marca="2:2")
                (self.pasta / "pedido.json").write_text(json.dumps(novo))
            return ["true"]

        with mock.patch.object(depois, "avisar_o_chief"), mock.patch.object(depois, "memoria_livre_gib", return_value=9.0), \
                mock.patch.object(depois, "comando_conferir", comando), mock.patch.object(depois, "comando_neon", return_value=["true"]):
            self.assertEqual(depois.rodar(self.p), 0)
        self.assertEqual(conferidos, ["/x/v.mp4", "/x/novo.mp4"])
        resultado = json.loads((self.pasta / "resultado.json").read_text())
        self.assertEqual((resultado["video"], resultado["marca"]), ("/x/novo.mp4", "2:2"))
        self.assertTrue((self.pasta / "PRONTO").exists())

    def test_neon_leva_o_video_e_a_pasta_no_pedido(self):
        pedido = depois.comando_neon(self.p)[2]
        self.assertIn("/x/v.mp4", pedido)
        self.assertIn(str(self.pasta) + "/neon/notas.json", pedido)

    def test_passo_passa_env_padrao_para_o_conferir(self):
        from scripts.video import transcricao_pc
        chamadas = []

        def iniciar_falso(comando, **opcoes):
            chamadas.append((comando, opcoes.get("env")))
            return SimpleNamespace(wait=lambda: 0)

        with mock.patch.object(depois, "avisar_o_chief"), mock.patch.object(depois, "memoria_livre_gib", return_value=9.0), \
                mock.patch.object(depois, "iniciar", side_effect=iniciar_falso), \
                mock.patch.object(transcricao_pc, "ambiente_padrao", return_value={"VIDEO_WHISPER_PC": "windows-pc"}):
            self.assertEqual(depois.rodar(self.p), 0)
        self.assertEqual(chamadas[0][1]["VIDEO_WHISPER_PC"], "windows-pc")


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

    def test_rascunho_nao_dispara(self):
        from scripts.video.montar import comando as mod
        with mock.patch.object(mod, "_modulo") as modulo:
            mod._e_depois(object(), "tudo", {"depois": True, "rascunho": True}, 0)
        modulo.return_value.disparar.assert_not_called()


if __name__ == "__main__":
    unittest.main()
