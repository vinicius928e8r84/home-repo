import contextlib
import json
import os
import shutil
import subprocess
import sys
import signal
import time
import types
import unittest
import uuid
from unittest import mock

from scripts.test_crew import CrewCase, git
from scripts.test_crew_vigia import VigiaCase

HORA = 3600
DIA = 24 * HORA
CHROME_DA_PESQUISA = "/Applications/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing --headless=new --user-data-dir=/tmp/nova-p16-mPtU"
CHROME_DO_PLAYWRIGHT = "/home/factory/.cache/ms-playwright/chromium-1243/chrome-linux64/chrome --headless --user-data-dir=/tmp/pm-e2e-nPt7qJ"
ANKI_DO_DONO = "/Applications/Anki.app/Contents/MacOS/anki"
TRAVA_NO_MAC = "/tmp/fm-mac.lock"
TRAVA_DO_MAC_NA_VPS = "/home/factory/crew-state/mac.lock"
TRAVA_E2E = "/home/factory/crew-state/e2e.lock"


def etime(segundos):
    dias, resto = divmod(segundos, DIA)
    horas, resto = divmod(resto, HORA)
    return "%s%02d:%02d:%02d" % ("%d-" % dias if dias else "", horas, resto // 60, resto % 60)


def listagem(procs=(), porta=(), travas=()):
    linhas = ["##procs"] + ["%7d %s %s" % (pid, etime(ha), comando) for pid, ha, comando in procs]
    linhas += ["##porta"] + [str(pid) for pid in porta]
    linhas += ["##travas"] + ["%d|%s|%s" % (pid, etime(ha), caminho) for pid, ha, caminho in travas]
    return "\n".join(linhas) + "\n"


class GcCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.gc = self.crew.module("time_gc")
        self.lugar = "vps"
        mock.patch.object(self.crew.module("time_recursos"), "aqui", lambda: self.lugar).start()
        self.addCleanup(mock.patch.stopall)
        self.leituras = dict(vps=listagem(), mac=listagem())
        self.mortos = []
        self.ler_real, self.matar_real = self.gc.ler, self.gc.matar
        self.gc.ler = self.ler
        self.gc.matar = lambda maquina, pids: self.mortos.append((maquina, sorted(pids)))

    def ler(self, maquina):
        leitura = self.leituras[maquina]
        if isinstance(leitura, Exception):
            raise leitura
        return leitura

    def rodar(self, horas=6, ver=False, maquina=None):
        return self.gc.comando(types.SimpleNamespace(horas=horas, ver=ver, maquina=maquina))

    def pids(self, resultado, maquina, lista="mortos"):
        return [p["pid"] for p in resultado["processos"][maquina][lista]]


class ProcessosDeProva(GcCase):
    def test_o_chrome_for_testing_de_4_dias_no_mac_some_e_o_anki_do_dono_fica(self):
        self.leituras["mac"] = listagem(procs=[(93001, 4 * DIA, CHROME_DA_PESQUISA), (500, 10 * DIA, ANKI_DO_DONO)], porta=[500])
        resultado = self.rodar()
        self.assertTrue(resultado["ok"])
        self.assertEqual(self.pids(resultado, "mac"), [93001])
        self.assertEqual(self.mortos, [("mac", [93001])])

    def test_o_chrome_do_playwright_velho_na_vps_tambem_some(self):
        self.leituras["vps"] = listagem(procs=[(1199076, 7 * HORA, CHROME_DO_PLAYWRIGHT), (1199096, 7 * HORA, "/x/chrome-headless-shell --type=gpu")])
        self.rodar()
        self.assertEqual(self.mortos, [("vps", [1199076, 1199096])])

    def test_prova_mais_nova_que_o_limite_fica(self):
        self.leituras["mac"] = listagem(procs=[(93001, 5 * HORA, CHROME_DA_PESQUISA)])
        resultado = self.rodar()
        self.assertEqual(self.mortos, [])
        self.assertEqual(self.pids(resultado, "mac"), [])
        self.rodar(horas=4)
        self.assertEqual(self.mortos, [("mac", [93001])])

    def test_processo_que_nao_e_de_prova_nunca_e_tocado(self):
        donos = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "pi --session-id home-t81", "sleep 999999",
                 "node /x/node_modules/.bin/playwright test --workers=2", ANKI_DO_DONO]
        self.leituras["mac"] = listagem(procs=[(100 + i, 30 * DIA, c) for i, c in enumerate(donos)])
        resultado = self.rodar()
        self.assertEqual(self.mortos, [])
        self.assertEqual(resultado["processos"]["mac"], dict(mortos=[], poupados=[]))

    def test_nada_que_pareca_anki_ou_cloakbrowser_e_tocado_nem_quem_escuta_na_8766(self):
        self.leituras["mac"] = listagem(porta=[302], procs=[
            (300, 9 * DIA, "Google Chrome for Testing --user-data-dir=/tmp/anki-de-teste-1"),
            (301, 9 * DIA, "Google Chrome for Testing --user-data-dir=~/Library/Application Support/CloakBrowser Manager/perfis/1"),
            (302, 9 * DIA, "Google Chrome for Testing --remote-debugging-port=9222"),
            (303, 9 * DIA, "~/aqt/chrome-headless-shell")])
        resultado = self.rodar()
        self.assertEqual(self.mortos, [])
        motivos = {p["pid"]: p["motivo"] for p in resultado["processos"]["mac"]["poupados"]}
        self.assertEqual(motivos, {300: "parece o Anki do Dono", 301: "parece o CloakBrowser do Dono", 302: "escuta na porta 8766", 303: "parece o Anki do Dono"})

    def test_ver_so_mostra(self):
        self.leituras["mac"] = listagem(procs=[(93001, 4 * DIA, CHROME_DA_PESQUISA)])
        resultado = self.rodar(ver=True)
        self.assertEqual(self.pids(resultado, "mac"), [93001])
        self.assertEqual(self.mortos, [])

    def test_maquina_limita_a_limpeza_a_ela(self):
        self.leituras["mac"] = listagem(procs=[(93001, 4 * DIA, CHROME_DA_PESQUISA)])
        self.leituras["vps"] = listagem(procs=[(1199076, 7 * HORA, CHROME_DO_PLAYWRIGHT)])
        resultado = self.rodar(maquina="mac")
        self.assertEqual(self.mortos, [("mac", [93001])])
        self.assertNotIn("vps", resultado["processos"])

    def test_mac_fora_do_ar_vira_erro_e_a_vps_segue(self):
        self.leituras["mac"] = self.crew.Fail("ssh", "cannot reach fm-mac")
        self.leituras["vps"] = listagem(procs=[(1199076, 7 * HORA, CHROME_DO_PLAYWRIGHT)])
        resultado = self.rodar()
        self.assertTrue(resultado["ok"])
        self.assertEqual(resultado["processos"]["mac"], dict(erro="cannot reach fm-mac"))
        self.assertEqual(self.mortos, [("vps", [1199076])])

    def test_no_pc_e_no_mac_nao_le_processos(self):
        for lugar in ("pc", "mac"):
            self.lugar = lugar
            self.leituras["mac"] = listagem(procs=[(93001, 4 * DIA, CHROME_DA_PESQUISA)])
            self.assertEqual(self.rodar()["processos"], {})
        self.assertEqual(self.mortos, [])


class Travas(GcCase):
    def test_quem_tem_a_trava_do_mac_e_o_que_ele_abriu_nao_sao_tocados(self):
        self.leituras["mac"] = listagem(
            procs=[(700, 2 * DIA, "Google Chrome for Testing --gc-dono-da-trava"), (701, 1 * DIA, CHROME_DA_PESQUISA), (702, 3 * DIA, CHROME_DA_PESQUISA)],
            travas=[(700, 2 * DIA, TRAVA_NO_MAC)])
        resultado = self.rodar()
        self.assertEqual(self.mortos, [("mac", [702])])
        motivos = {p["pid"]: p["motivo"] for p in resultado["processos"]["mac"]["poupados"]}
        self.assertEqual(motivos, {700: "tem a trava /tmp/fm-mac.lock", 701: "abriu depois que o pid 700 pegou a trava /tmp/fm-mac.lock"})

    def test_a_trava_do_mac_na_vps_tambem_protege_o_que_roda_no_mac(self):
        self.leituras["vps"] = listagem(travas=[(4100, 2 * DIA, TRAVA_DO_MAC_NA_VPS)])
        self.leituras["mac"] = listagem(procs=[(701, 1 * DIA, CHROME_DA_PESQUISA), (702, 3 * DIA, CHROME_DA_PESQUISA)])
        self.rodar()
        self.assertEqual(self.mortos, [("mac", [702])])

    def test_a_trava_do_e2e_protege_a_vps_e_nao_o_mac(self):
        self.leituras["vps"] = listagem(procs=[(800, 8 * HORA, CHROME_DO_PLAYWRIGHT)], travas=[(799, 9 * HORA, TRAVA_E2E)])
        self.leituras["mac"] = listagem(procs=[(801, 8 * HORA, CHROME_DA_PESQUISA)])
        self.rodar()
        self.assertEqual(self.mortos, [("mac", [801])])

    def test_sem_a_leitura_da_vps_o_mac_nao_e_tocado(self):
        self.leituras["vps"] = self.crew.Fail("gc", "ps quebrou")
        self.leituras["mac"] = listagem(procs=[(702, 3 * DIA, CHROME_DA_PESQUISA)])
        resultado = self.rodar()
        self.assertEqual(self.mortos, [])
        self.assertIn("nada foi morto", resultado["processos"]["mac"]["erro"])

    def test_trava_de_idade_desconhecida_protege_tudo(self):
        self.leituras["mac"] = "##procs\n702 3-00:00:00 %s\n##travas\n700||%s\n" % (CHROME_DA_PESQUISA, TRAVA_NO_MAC)
        self.rodar()
        self.assertEqual(self.mortos, [])


class FakeHerdrComPasta:
    def __init__(self, herdr):
        self.herdr, self.cwd = herdr, {}
        herdr.handlers[("pane", "get")] = self.pane_get

    def pane_get(self, step, *args):
        resposta = self.herdr.pane_get(step, *args)
        resposta["result"]["pane"]["cwd"] = self.cwd.get(args[2], "")
        return resposta


class WorkersFechados(GcCase):
    def setUp(self):
        super().setUp()
        self.paineis = FakeHerdrComPasta(self.herdr)

    def fechado(self, nome, pane, task, branch=None):
        pasta = os.path.join(self.home, "worktrees", "Test-" + task).replace("\\", "/")
        branch = branch or "pi/" + task
        subprocess.run(["git", "-C", self.repo, "worktree", "add", "-q", "-b", branch, pasta], check=True, capture_output=True)
        meta = self.add_worker(nome, pane, worktree=pasta, branch=branch, closed="2026-12-01T10:00:00+00:00")
        self.paineis.cwd[pane] = pasta
        return meta

    def test_painel_e_pasta_de_worker_fechado_somem(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        resultado = self.rodar()
        self.assertEqual(resultado["paineis"], [dict(worker="t-velho", pane="w4:p7")])
        self.assertEqual(resultado["pastas"], [dict(worker="t-velho", pasta=meta["worktree"])])
        self.assertFalse(self.herdr.panes["w4:p7"]["alive"])
        self.assertFalse(os.path.exists(meta["worktree"]))
        self.assertNotIn("velho", subprocess.run(["git", "-C", self.repo, "worktree", "list"], capture_output=True, text=True).stdout)

    def test_worker_aberto_nao_e_tocado(self):
        aberto = self.fechado("t-aberto", "w4:p8", "aberto")
        aberto.pop("closed")
        with open(os.path.join(self.state, "t-aberto", "meta.json"), "w") as f:
            json.dump(aberto, f)
        resultado = self.rodar()
        self.assertEqual((resultado["paineis"], resultado["pastas"]), ([], []))
        self.assertTrue(self.herdr.panes["w4:p8"]["alive"])
        self.assertTrue(os.path.isdir(aberto["worktree"]))

    def test_painel_que_agora_mostra_outra_pasta_fica(self):
        self.fechado("t-velho", "w4:p7", "velho")
        self.paineis.cwd["w4:p7"] = os.path.join(self.home, "worktrees", "Test-outro")
        resultado = self.rodar()
        self.assertEqual(resultado["paineis"], [])
        self.assertTrue(self.herdr.panes["w4:p7"]["alive"])

    def test_pasta_que_agora_e_de_outra_branch_fica(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        subprocess.run(["git", "-C", meta["worktree"], "checkout", "-q", "-b", "outra"], check=True)
        resultado = self.rodar()
        self.assertEqual(resultado["pastas"], [])
        self.assertTrue(os.path.isdir(meta["worktree"]))

    def test_painel_e_pasta_de_um_aberto_com_o_mesmo_painel_ficam(self):
        self.fechado("t-velho", "w4:p7", "velho")
        self.add_worker("t-novo", "w4:p7", worktree=os.path.join(self.home, "worktrees", "Test-velho").replace("\\", "/"))
        resultado = self.rodar()
        self.assertEqual((resultado["paineis"], resultado["pastas"]), ([], []))

    def test_ver_so_mostra(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        resultado = self.rodar(ver=True)
        self.assertEqual(len(resultado["paineis"]) + len(resultado["pastas"]), 2)
        self.assertTrue(self.herdr.panes["w4:p7"]["alive"])
        self.assertTrue(os.path.isdir(meta["worktree"]))

    def pasta_fica(self, meta, motivo):
        resultado = self.rodar()
        self.assertEqual(resultado["pastas"], [])
        self.assertTrue(os.path.isdir(meta["worktree"]))
        self.assertTrue(any(motivo in nota for nota in resultado["notas"]), resultado["notas"])

    def test_pasta_com_arquivo_sem_commit_fica(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        with open(os.path.join(meta["worktree"], "rascunho.txt"), "w") as f:
            f.write("trabalho")
        self.pasta_fica(meta, "sem commit")
        self.assertTrue(os.path.isfile(os.path.join(meta["worktree"], "rascunho.txt")))

    def test_pasta_com_commit_nao_empurrado_fica(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        with open(os.path.join(meta["worktree"], "feito.txt"), "w") as f:
            f.write("trabalho")
        git(meta["worktree"], "add", ".")
        git(meta["worktree"], "commit", "-q", "-m", "feito")
        self.pasta_fica(meta, "não empurrado")

    def test_pasta_que_nao_e_um_repositorio_git_fica(self):
        meta = self.fechado("t-velho", "w4:p7", "velho")
        git(self.repo, "worktree", "remove", "--force", meta["worktree"])
        os.makedirs(meta["worktree"])
        with open(os.path.join(meta["worktree"], "notas.txt"), "w") as f:
            f.write("trabalho")
        self.pasta_fica(meta, "repositório git")


class Leitura:
    def __init__(self, terminou):
        self.terminou = terminou

    def poll(self):
        return 0 if self.terminou else None


class NoVigia(VigiaCase):
    def setUp(self):
        super().setUp()
        self.modulo = self.crew.module("time_gc")
        self.disparos = []
        self.terminou = True
        self.modulo.disparar = lambda: self.disparos.append(self.clock.now) or Leitura(self.terminou)
        self.add_worker()

    def test_o_vigia_roda_o_gc_uma_vez_por_hora(self):
        self.rodada()
        self.assertEqual(len(self.disparos), 1)
        for _ in range(3):
            self.rodada(minutos=15)
        self.assertEqual(len(self.disparos), 1)
        self.rodada(minutos=20)
        self.assertEqual(len(self.disparos), 2)

    def test_o_vigia_de_uma_maquina_de_trabalho_tambem_roda(self):
        os.environ["CREW_CHIEF_EM"] = "vps"
        self.addCleanup(os.environ.pop, "CREW_CHIEF_EM", None)
        self.crew.module("time_empurrar").rodada = lambda: None
        self.rodada()
        self.assertEqual(len(self.disparos), 1)

    def test_enquanto_o_anterior_roda_o_vigia_nao_abre_outro(self):
        self.terminou = False
        self.rodada()
        self.rodada(minutos=120)
        self.assertEqual(len(self.disparos), 1)

    def test_o_gc_roda_num_processo_a_parte(self):
        abertos = []
        self.modulo.subprocess = types.SimpleNamespace(Popen=lambda argv, **kw: abertos.append(argv) or Leitura(False), DEVNULL=-3)
        self.modulo.disparar_original()
        self.assertEqual([os.path.basename(abertos[0][1]), abertos[0][-1]], ["time_cli.py", "gc"])


@unittest.skipUnless(sys.platform.startswith("linux") and all(shutil.which(p) for p in ("flock", "lslocks", "bash")), "o processo plantado usa bash, flock e lslocks do Linux")
class ProcessoPlantadoDeVerdade(GcCase):
    def setUp(self):
        super().setUp()
        self.marca = "gc-plantado-%s" % uuid.uuid4().hex
        self.gc.ler = self.so_o_plantado
        self.gc.matar = self.matar_real

    def so_o_plantado(self, maquina):
        if maquina == "mac":
            return listagem()
        texto = self.ler_real(maquina)
        return "".join(linha for linha in texto.splitlines(True) if linha.startswith("##") or self.marca in linha or self.tmp in linha or "falhou" in linha)

    def plantar(self, *antes, trava=None):
        processo = subprocess.Popen(list(antes) + ["bash", "-c", 'exec -a "Google Chrome for Testing %s" sleep 600' % self.marca], start_new_session=True)
        self.addCleanup(self.derrubar, processo)
        prazo = time.time() + 20
        while time.time() < prazo:
            lido = self.gc.entender(self.so_o_plantado("vps"))
            if any(p["comando"].startswith("Google Chrome") for p in lido["procs"]) and (trava is None or lido["travas"]):
                return processo
            time.sleep(0.2)
        self.fail("o processo plantado não apareceu no ps (ou a trava no lslocks) em 20 s")

    def derrubar(self, processo):
        with contextlib.suppress(ProcessLookupError):
            os.killpg(processo.pid, signal.SIGKILL)
        processo.wait()

    def test_a_sobra_plantada_some(self):
        processo = self.plantar()
        resultado = self.rodar(horas=0)
        self.assertEqual(len(resultado["processos"]["vps"]["mortos"]), 1)
        self.assertIsNotNone(processo.wait(timeout=10))

    def test_a_sobra_de_quem_tem_a_trava_fica(self):
        trava = os.path.join(self.home, "crew-state", "e2e.lock")
        os.makedirs(os.path.dirname(trava))
        processo = self.plantar("flock", trava, trava=trava)
        resultado = self.rodar(horas=0)
        self.assertEqual(resultado["processos"]["vps"]["mortos"], [])
        motivos = sorted(p["motivo"].split(" ")[0] for p in resultado["processos"]["vps"]["poupados"])
        self.assertEqual(motivos, ["abriu", "tem"])
        self.assertIsNone(processo.poll())

    def test_a_sobra_de_quem_tem_a_trava_fica_mesmo_com_o_lslocks_quebrado(self):
        trava = os.path.join(self.home, "crew-state", "e2e.lock")
        os.makedirs(os.path.dirname(trava))
        processo = self.plantar("flock", trava, trava=trava)
        quebrado = os.path.join(self.tmp, "lslocks-quebrado")
        os.makedirs(quebrado)
        with open(os.path.join(quebrado, "lslocks"), "w") as f:
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(quebrado, "lslocks"), 0o755)
        with mock.patch.dict(os.environ, PATH=quebrado + os.pathsep + os.environ["PATH"]):
            resultado = self.rodar(horas=0)
        self.assertIn("lslocks", resultado["processos"]["vps"]["erro"])
        self.assertIsNone(processo.poll())


if __name__ == "__main__":
    unittest.main()
