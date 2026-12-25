import contextlib
import datetime
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import base  # noqa: E402
import fila_dos_pods  # noqa: E402
import pods  # noqa: E402
import trabalho  # noqa: E402
from apoio_de_teste import ABRIR, TAREFA, TOKEN, Caso  # noqa: E402


class Trabalho(Caso):
    def rodada(self, relatorio=None, **vistos):
        fila, metas, prontos, caidos = (vistos.get(campo, ()) for campo in ("fila", "metas", "prontos", "caidos"))

        def coletar(_):
            os.makedirs(base.caminho("relatorios"), exist_ok=True)
            if relatorio is not None:
                with open(base.caminho("relatorios/w1.md"), "w", encoding="utf-8") as f:
                    f.write(relatorio)
            return True
        trocas = dict(do_pod=lambda _: [dict(name=n) for n in metas], parados=lambda *_: set(prontos), mortos=lambda *_: set(caidos),
                      crew=lambda *_: dict(ok=True, fila=[dict(name=n) for n in fila]), coletar=coletar, publicar_todos=lambda *_: True,
                      medir=lambda _: (False, False))
        with open(base.SEGREDO, "w", encoding="utf-8") as f:
            f.write("x")
        with contextlib.ExitStack() as pilha:
            for nome, falso in trocas.items():
                pilha.enter_context(mock.patch.object(trabalho, nome, falso, create=True))
            pilha.enter_context(mock.patch.object(pods, "acordar"))
            pods.cuidar("pod-1", base.ler()["pods"]["pod-1"], time.time())
        return base.ler()["tarefas"][0]

    def com_tarefa_aberta(self, ha_segundos):
        self.ligar("--sim-do-dono", "--pods", "1")
        with base.mudar() as estado:
            estado["tarefas"] = [dict(tarefa="t1", repo="home-repo", estado="aberta", pod="pod-1", worker="w1", desde=time.time() - ha_segundos)]

    def test_tarefa_na_fila_do_crew_nao_e_pronta(self):
        self.com_tarefa_aberta(5000)
        self.assertEqual(self.rodada(fila=["w1"])["estado"], "aberta")

    def test_tarefa_que_acabou_de_abrir_nao_e_pronta(self):
        self.com_tarefa_aberta(5)
        self.assertEqual(self.rodada()["estado"], "aberta")

    def test_pronta_so_com_relatorio_nao_vazio_na_vps(self):
        self.com_tarefa_aberta(5000)
        self.assertEqual(self.rodada(metas=["w1"], prontos=["w1"])["estado"], "aberta")
        self.assertEqual(self.rodada(metas=["w1"], prontos=["w1"], relatorio="")["estado"], "aberta")
        self.assertEqual(self.rodada(metas=["w1"], prontos=["w1"], relatorio="feito")["estado"], "pronta")

    def test_sem_agente_e_sem_relatorio_volta_duas_vezes_e_falha(self):
        self.com_tarefa_aberta(5000)
        for vez, esperado in ((1, "espera"), (2, "espera"), (2, "falhou")):
            tarefa = self.rodada(metas=["w1"], caidos=["w1"])
            self.assertEqual((tarefa["estado"], tarefa["repetida"]), (esperado, vez))
            self.assertIn("sem relatório", tarefa["motivo"])
            with base.mudar() as estado:
                if esperado == "espera":
                    estado["tarefas"][0]["estado"] = "aberta"

    def abre_com(self, falta_para_o_fim, recusou=False, folga=(True, True), leve=False):
        self.com_tarefa_aberta(5)
        with base.mudar() as estado:
            estado["fim"] = time.time() + falta_para_o_fim
            estado["tarefas"][0].update(estado="espera", leve=leve)
        with mock.patch.object(trabalho, "medir", return_value=folga), mock.patch.object(trabalho, "cota_fechada", return_value=recusou), \
                mock.patch.object(trabalho, "acertar_as_abertas", return_value=(0, 0)), mock.patch.object(trabalho, "andar_a_fila") as andar:
            trabalho.alimentar("pod-1", [], set())
        with base.mudar() as estado:
            estado["fim"] = time.time() + 6 * 3600
        return andar.called

    def test_nada_novo_nos_ultimos_15_minutos_nem_com_o_claude_no_limite(self):
        self.assertTrue(self.abre_com(1000))
        self.assertFalse(self.abre_com(800))
        self.assertFalse(self.abre_com(3600, recusou=True))

    def test_com_o_processador_cheio_so_entra_tarefa_leve(self):
        self.assertFalse(self.abre_com(3600, folga=(True, False)))
        self.assertTrue(self.abre_com(3600, folga=(True, False), leve=True))
        self.assertFalse(self.abre_com(3600, folga=(False, False), leve=True))

    def test_limite_sobe_de_dois_em_dois_so_com_folga(self):
        self.com_tarefa_aberta(5)
        with base.mudar() as estado:
            estado["agentes"] = 20
        self.assertEqual(trabalho.vagas_do_pod("pod-1", 11, True), 12)
        self.assertEqual(trabalho.vagas_do_pod("pod-1", 12, False), 12)
        self.assertEqual(trabalho.vagas_do_pod("pod-1", 12, True), 14)
        self.assertEqual(trabalho.vagas_do_pod("pod-1", 14, True), 14)
        with mock.patch("time.time", return_value=time.time() + 200):
            self.assertEqual(trabalho.vagas_do_pod("pod-1", 14, True), 16)

    def test_pressao_de_cpu_alta_fecha_a_porta(self):
        self.com_tarefa_aberta(5)
        for pressao, cabe in (("10.0", True), ("90.1", False)):
            with mock.patch.object(base, "no_pod", return_value=mock.Mock(stdout="100\n200\n%s\n" % pressao)):
                self.assertEqual(trabalho.medir("pod-1")[0], cabe)

    def test_cota_avisa_nos_85_e_so_para_quando_o_claude_recusa(self):
        os.makedirs(self.pasta.name + "/crew")
        with mock.patch.dict(os.environ, CREW_STATE_DIR=self.pasta.name + "/crew"), mock.patch.object(base, "avisar") as avisar:
            for usado, status, fechada, avisos in ((84, "allowed_warning", False, 0), (85, "allowed_warning", False, 1), (90, "allowed_warning", False, 1), (99, "rejected", True, 2)):
                with open(self.pasta.name + "/crew/_cota.json", "w", encoding="utf-8") as f:
                    json.dump(dict(status=status, janelas={"7d": dict(usado=usado), "5h": None}), f)
                self.assertEqual(trabalho.cota_fechada(), fechada)
                self.assertEqual(avisar.call_count, avisos)

    def test_tarefa_so_avanca_branch_pi(self):
        arquivo = self.pasta.name + "/t.json"
        tarefa = dict(repo="home-repo", tarefa="achados-1", tipo="implement", triagem="x", pedido="x", pronto="x")
        for avanca, vale in (("pi/x", True), ("main", False)):
            with open(arquivo, "w", encoding="utf-8") as f:
                json.dump([dict(tarefa, avanca=avanca)], f)
            if vale:
                self.assertEqual(len(trabalho.ler_tarefas(arquivo)), 1)
            else:
                self.assertRaises(SystemExit, trabalho.ler_tarefas, arquivo)

    def test_cerca_prende_a_familia_inteira_em_metade_dos_nucleos(self):
        familia = subprocess.Popen(["bash", "-c", "sleep 30 & echo $!; wait"], env=dict(os.environ, CREW_AGENT_NAME="caca-x"), stdout=subprocess.PIPE, text=True)
        self.addCleanup(subprocess.run, ["pkill", "-P", str(familia.pid)])
        neto = int(familia.stdout.readline())
        feito = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(trabalho.__file__)), "cerca.py"), "caca-x"],
                               capture_output=True, text=True, check=True)
        self.assertGreaterEqual(int(feito.stdout), 2)
        for pid in (familia.pid, neto):
            self.assertLessEqual(len(os.sched_getaffinity(pid)), max(1, len(os.sched_getaffinity(1)) // 2))
        self.assertEqual(os.sched_getaffinity(0), os.sched_getaffinity(1))

    def test_respiro_curto_so_nos_pods(self):
        fila = mock.Mock(ABERTAS_NA_RODADA={"pod-1": ["w"]}, recem_abertos=lambda lugar: ["o de sempre"], vagas_sem_respiro=lambda leitura: 1)
        fila_dos_pods.encurtar(fila)
        self.assertEqual([fila.recem_abertos(lugar) for lugar in ("pod-1", "pod-2", "vps")], [["w"], [], ["o de sempre"]])
        self.assertEqual(fila.vagas_sem_respiro({}), 5)

    def test_duas_aberturas_juntas_nao_apagam_o_registro_uma_da_outra(self):
        livro = os.path.join(base.PASTA, "livro.json")

        def modulo():
            uma = mock.Mock(caminho_do_livro=lambda: livro, ler_livro=lambda: json.load(open(livro, encoding="utf-8")))
            fila_dos_pods.gravar_sem_perder(uma)
            return uma

        with open(livro, "w", encoding="utf-8") as f:
            json.dump({"velha": {"w": 1}, "sai": {}}, f)
        um, outro = modulo(), modulo()
        do_um, do_outro = um.ler_livro(), outro.ler_livro()
        do_um["a"] = {"w": 2}
        do_outro["velha"]["w"] = 3
        del do_outro["sai"]
        um.gravar_livro(do_um)
        outro.gravar_livro(do_outro)
        self.assertEqual(um.ler_livro(), {"velha": {"w": 3}, "a": {"w": 2}})

    def test_abre_varias_por_rodada_e_nenhuma_no_pod_fechado(self):
        for fechado, esperado in ((False, 10), (True, 0)):
            with base.mudar() as estado:
                estado.update(pods={"pod-1": dict(criado=0, preco=0, vagas=12, sem_novas=fechado)}, agentes=12, cota_liberada=True, fim=time.time() + 9999)
                estado["tarefas"] = [dict(TAREFA, tarefa="t%d" % n, estado="espera", leve=True) for n in range(14)]
            with mock.patch.object(trabalho, "medir", return_value=(True, True)), mock.patch.object(trabalho, "cota_fechada", return_value=False), \
                    mock.patch.object(trabalho, "acertar_as_abertas", return_value=(0, 0)), mock.patch.object(trabalho, "andar_a_fila"), \
                    mock.patch.object(trabalho, "abrir", return_value=dict(estado="aberta")):
                trabalho.alimentar("pod-1", [], set())
            self.assertEqual(sum(t["estado"] == "aberta" for t in base.ler()["tarefas"]), esperado)

    def test_a_rodada_dos_pods_nao_abre_tarefa_da_vps_nem_fecha_worker(self):
        espera = [dict(name="da-vps", pedido=dict(host=None)), dict(name="do-pod", pedido=dict(host="pod-1"))]
        fila = mock.Mock(ler_com_trava=lambda: espera)
        fechar = fila.fechar_o_mais_antigo
        fila_dos_pods.so_as_dos_pods(fila)
        self.assertEqual([t["name"] for t in fila.ler_com_trava()], ["do-pod"])
        fila.fechar_o_mais_antigo()
        fechar.assert_not_called()

    def test_tarefa_que_nao_publica_fica_na_vps(self):
        self.com_tarefa_aberta(5)
        with base.mudar() as estado:
            estado["tarefas"][0]["publicar"] = False
        meta = dict(name="w1", repo="home-repo", branch="pi/t1")
        with mock.patch.object(trabalho, "git", return_value=mock.Mock(stdout="abc")), mock.patch.object(trabalho, "enviar") as enviar, \
                mock.patch.object(trabalho, "motivo_para_segurar", return_value=None), mock.patch.object(base, "avisar") as avisar:
            trabalho.publicar("pod-1", meta)
        enviar.assert_not_called()
        self.assertIn("não publicar", avisar.call_args[0][0])

    def test_tentativa_antiga_e_worker_desconhecido_tambem_ficam_na_vps(self):
        with base.mudar() as estado:
            estado["tarefas"] = [dict(tarefa="t1", publicar=False, worker="pm-t1-r1", estado="aberta"), dict(tarefa="t2", worker="pm-t2-r1", estado="aberta")]
        self.assertEqual([trabalho.fica_na_vps(w) for w in ("pm-t1", "pm-t1-r1", "pm-outro", "pm-t2", "pm-t2-r1")], [True, True, True, False, False])

    def test_na_espera_do_crew_a_tarefa_nao_entra_na_fila_dele(self):
        with mock.patch.object(trabalho, "branch_ja_existe", return_value=False), mock.patch.object(trabalho, "crew", return_value=dict(ok=True, queued=True, espera="respiro")) as crew:
            self.assertEqual(ABRIR(TAREFA, "pod-1", False)["estado"], "espera")
        self.assertEqual(crew.call_count, 1)

    def test_quem_falhou_ao_abrir_volta_para_a_fila_com_o_motivo(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch.dict(os.environ, CREW_STATE_DIR=pasta), \
                mock.patch.object(trabalho, "na_fila_do_crew", return_value=set()), mock.patch.object(trabalho, "mortos", return_value=set()):
            for tipo, esperado in (("spawned", "aberta"), ("spawn_failed", "espera")):
                with open(os.path.join(pasta, "events.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps(dict(at=datetime.datetime.now().astimezone().isoformat(), kind=tipo, worker="w1", error="sem painel")) + "\n")
                with base.mudar() as estado:
                    estado["tarefas"] = [dict(TAREFA, estado="aberta", pod="pod-1", worker="w1", desde=time.time())]
                trabalho.acertar_as_abertas("pod-1", [], set())
                self.assertEqual(base.ler()["tarefas"][0]["estado"], esperado)
        self.assertIn("sem painel", base.ler()["tarefas"][0]["motivo"])

    def test_reserva_que_sobrou_de_uma_rodada_morta_volta(self):
        with base.mudar() as estado:
            estado["tarefas"] = [dict(TAREFA, estado="espera", leve=True)]
        self.assertEqual(trabalho.reservar(False)["tarefa"], TAREFA["tarefa"])
        self.assertIsNone(trabalho.reservar(False))
        trabalho.soltar_as_reservas()
        self.assertEqual(base.ler()["tarefas"][0]["estado"], "espera")

    def test_branch_que_ja_existe_e_recusada(self):
        achou = subprocess.CompletedProcess([], 0, "abc refs/heads/pi/conserto-x\n", "")
        with mock.patch.object(subprocess, "run", return_value=achou), mock.patch.object(trabalho, "crew") as crew:
            self.assertEqual(ABRIR(TAREFA, "pod-1", False)["estado"], "recusada")
        crew.assert_not_called()

    def test_segura_commit_com_segredo_ou_workflow(self):
        with tempfile.TemporaryDirectory() as repo, mock.patch.object(trabalho, "clone_na_vps", return_value=repo):
            def comitar(arquivo, texto):
                os.makedirs(os.path.dirname(os.path.join(repo, arquivo)), exist_ok=True)
                with open(os.path.join(repo, arquivo), "w", encoding="utf-8") as f:
                    f.write(texto)
                subprocess.run(["git", "-C", repo, "add", "-A"], check=True)
                subprocess.run(["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "m"], check=True)
            subprocess.run(["git", "init", "-q", repo], check=True)
            comitar("a.txt", "a")
            comitar("a.txt", "b")
            self.assertIsNone(trabalho.motivo_para_segurar("x", "HEAD~1..HEAD"))
            comitar("a.txt", TOKEN)
            comitar("a.txt", "limpo")
            self.assertIn("segredo", trabalho.motivo_para_segurar("x", "HEAD~2..HEAD"))
            comitar(".github/workflows/x.yml", "a")
            self.assertIn(".github", trabalho.motivo_para_segurar("x", "HEAD~1..HEAD"))


if __name__ == "__main__":
    unittest.main()
