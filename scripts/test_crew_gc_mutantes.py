import os
import shutil
import unittest

from scripts.test_crew_gc import HORA, TRAVA_DO_MAC_NA_VPS, TRAVA_E2E, CHROME_DO_PLAYWRIGHT, GcCase, listagem


class Sobras(GcCase):
    @unittest.skipUnless(os.name == "posix" and shutil.which("sh"), "roda no sh")
    def test_script_que_sai_com_erro_sem_dizer_nada_leva_o_codigo(self):
        with self.assertRaises(self.crew.Fail) as erro:
            self.gc.rodar_aqui("exit 3\n")
        self.assertEqual(erro.exception.error, "exit 3")

    def test_quem_tem_a_segunda_trava_e_poupado_pelo_nome_dela(self):
        self.leituras["vps"] = listagem(procs=[(11, 7 * HORA, CHROME_DO_PLAYWRIGHT), (12, 7 * HORA, CHROME_DO_PLAYWRIGHT)],
                                        travas=[(11, HORA, TRAVA_E2E), (12, HORA, TRAVA_DO_MAC_NA_VPS)])
        poupados = self.rodar()["processos"]["vps"]["poupados"]
        self.assertEqual({p["pid"]: p["motivo"] for p in poupados}, {11: "tem a trava " + TRAVA_E2E, 12: "tem a trava " + TRAVA_DO_MAC_NA_VPS})


class Paineis(GcCase):
    def test_painel_que_o_herdr_nao_conhece_nao_sobra(self):
        self.crew.pane_info = lambda painel: None
        self.assertFalse(self.gc.painel_sobrando(dict(pane="w9:p1", worktree=self.tmp), []))

    def test_painel_que_nao_fecha_vira_nota(self):
        def herdr(*args):
            raise self.crew.Fail("gc", "herdr fora")

        self.crew.herdr = herdr
        feito = dict(paineis=[], notas=[])
        self.gc.fechar_painel(dict(name="t-x", pane="w9:p1"), False, feito)
        self.assertEqual(feito, dict(paineis=[], notas=["painel w9:p1 de t-x: herdr fora"]))

    def test_um_worker_aberto_nao_para_a_limpeza_dos_fechados_depois_dele(self):
        metas = [dict(name="aberto", closed=False), dict(name="fechado", closed=True, pane="w9:p1", worktree=self.tmp)]
        self.crew.workers = lambda todos=False: metas if todos else []
        self.gc.painel_sobrando = lambda meta, abertos: True
        self.gc.pasta_sobrando = lambda meta, abertos: False
        self.assertEqual(self.gc.limpar_workers(True)["paineis"], [dict(worker="fechado", pane="w9:p1")])
