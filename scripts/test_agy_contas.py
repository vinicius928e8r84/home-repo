import os
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import Mock, patch

from scripts import agy_contas as agy

CASAS_DE_VERDADE = agy.CONTAS


class Contas(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.enterContext(patch.dict(os.environ, CREW_STATE_DIR=tmp.name, SSH_CONNECTION="herdada"))
        self.agora = self.enterContext(patch.object(agy.time, "time", return_value=1000))
        self.a, self.b = str(self.pasta / "a"), str(self.pasta / "b")
        self.enterContext(patch.object(agy, "CONTAS", (self.a, self.b)))

    def test_o_login_fica_fora_do_tmp_que_esvazia_ao_reiniciar(self):
        for casa in CASAS_DE_VERDADE:
            self.assertTrue(casa.startswith(os.path.expanduser("~/")), casa)

    def test_ambiente_de_cada_login(self):
        self.assertNotIn("SSH_CONNECTION", agy.ambiente(self.a))
        self.assertEqual(agy.ambiente(self.b)["SSH_CONNECTION"], "1")
        self.assertEqual(os.environ["SSH_CONNECTION"], "herdada")

    def test_pula_ate_o_segundo_da_volta(self):
        tentar = Mock(side_effect=[(3, "429 Resets in 58h18m39s"), (0, ""), (0, ""), (0, "")])
        self.assertEqual(agy.executar(tentar), 0)
        self.agora.return_value += 58 * 3600 + 18 * 60 + 38
        agy.executar(tentar)
        self.agora.return_value += 1
        agy.executar(tentar)
        self.assertEqual([c.args[0] for c in tentar.call_args_list], [self.a, self.b, self.b, self.a])

    def test_duas_sem_cota_informa_primeira_volta_sem_tentar_de_novo(self):
        tentar = Mock(side_effect=[(3, "RESOURCE_EXHAUSTED Resets in 2h"), (3, "429 Resets in 5m")])
        for _ in range(2):
            with self.assertRaisesRegex(agy.SemCota, "sem cota nas duas contas.*" + datetime.fromtimestamp(1300).strftime("%H:%M:%S")):
                agy.executar(tentar)
        self.assertEqual(tentar.call_count, 2)

    def test_erro_comum_nao_troca(self):
        tentar = Mock(return_value=(7, "permissão negada"))
        self.assertEqual(agy.executar(tentar), 7)
        tentar.assert_called_once_with(self.a)

    def test_conta_fixa_nao_troca(self):
        tentar = Mock(return_value=(3, "429 Resets in 1h"))
        with self.assertRaises(agy.SemCota):
            agy.executar(tentar, self.b)
        tentar.assert_called_once_with(self.b)

    def test_sem_cota_na_ultima_tentativa_apaga_as_duas_saidas(self):
        arquivos = ("notas.json", "report.md")

        def tentar(casa, log):
            for nome in arquivos:
                (self.pasta / nome).write_text(casa)
            log.write('{"event":"result","result":{"status":"ERROR","error":"Individual quota reached. Resets in 1h"}}')
            return 3

        with self.assertRaises(agy.SemCota):
            agy.neon(self.pasta, tentar, arquivos=arquivos)
        for nome in arquivos:
            self.assertFalse((self.pasta / nome).exists())

    def test_neon_limpa_parciais_e_nao_confunde_sucesso_com_erro(self):
        def tentar(casa, log):
            for nome in ("report.md", "notas.json"):
                arquivo = self.pasta / nome
                self.assertFalse(arquivo.exists())
                arquivo.write_text(casa)
            if casa == self.a:
                log.write("AGY_ERROR: RESOURCE_EXHAUSTED Resets in 1h")
                return 3
            log.write("AGY_ERROR: 429 Resets in 3h\n")
            log.write('{"event":"result","result":{"status":"SUCCESS","response":"429"}}')
            return 0

        self.assertEqual(agy.neon(self.pasta, tentar, arquivos=("notas.json", "report.md")), 0)
        self.assertEqual((self.pasta / "notas.json").read_text(), self.b)
        self.assertNotIn("RESOURCE_EXHAUSTED", (self.pasta / "rodada.jsonl").read_text())
