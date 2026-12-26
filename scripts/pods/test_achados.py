import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api  # noqa: E402
import base  # noqa: E402
import entrega  # noqa: E402
import fila_dos_pods  # noqa: E402
import pods  # noqa: E402
import relogio  # noqa: E402
import trabalho  # noqa: E402
from apoio_de_teste import ABRIR, AVISAR, TAREFA, Caso  # noqa: E402
from apoio_do_pod import CasoComPod  # noqa: E402

VENCEU = subprocess.TimeoutExpired("x", 60)
DO_LIVRO = """
import sys
sys.path[:0] = [%r, %r]
import crew, fila_dos_pods
fila_dos_pods.encurtar(crew.module("crew_fila"))
fila_dos_pods.so_as_dos_pods(crew.module("crew_fila"))
for n in range(40):
    with crew.module("crew_uma_revisao").mudar_livro() as livro:
        livro["%%s-%%d" %% (sys.argv[1], n)] = dict(worker=sys.argv[1])
"""
DA_FILA = """
import datetime, json, os, sys
sys.path[:0] = [%r, %r]
import crew, fila_dos_pods
fila = crew.module("crew_fila")
def abrir(nome):
    os.makedirs(os.path.join(crew.STATE, nome))
    crew.write_meta(dict(name=nome, host="pod-1", started=crew.now(), state_file=os.path.join(crew.STATE, nome, "state.json")))
abrir("antigo")
fila_dos_pods.encurtar(fila)
antes = fila.recem_abertos("pod-1")
abrir("novo")
sys.stdout.write(json.dumps([antes, fila.recem_abertos("pod-1"), fila.vagas_sem_respiro({})]))
"""


class Despedida(CasoComPod):
    def test_02_com_o_ssh_caido_nao_fecha_nem_apaga_e_depois_entrega_tudo(self):
        self.api.pods["p1"] = dict(id="p1", name="crew-noite-pod-1")
        self.ligar_defeito("ssh-caiu")
        self.assertFalse(pods.apagar_tudo(com_calma=True, exigir_coleta=True))
        self.assertEqual((self.fechados(), list(self.api.pods)), ([], ["p1"]))
        self.assertIn("não fechei nenhum agente", " ".join(self.avisos))
        self.tirar_defeito("ssh-caiu")
        self.assertTrue(pods.apagar_tudo(com_calma=True, exigir_coleta=True))
        self.assertEqual((self.fechados(), self.api.pods), (["home-t1"], {}))
        self.assertEqual(self.na_origem("pi/t1"), "pi/t1")
        self.assertEqual(self.git("origem", "show", "pi/t1:feito.txt"), "trabalho sem commit")
        self.assertTrue(trabalho.relatorio_na_vps("home-t1"))

    def test_02_salvou_mas_nao_buscou_tambem_nao_fecha(self):
        with mock.patch.object(entrega, "coletar", return_value=False):
            self.assertFalse(entrega.despedir("pod-1"))
        with mock.patch.object(entrega, "salvar", return_value=False):
            self.assertFalse(entrega.despedir("pod-1"))
        self.assertEqual(self.fechados(), [])

    def test_05_ssh_mudo_no_relatorio_nao_conta_como_coletado(self):
        self.ligar_defeito("relatorio-mudo")
        self.assertFalse(entrega.coletar("pod-1"))
        self.assertFalse(trabalho.relatorio_na_vps("home-t1"))
        self.tirar_defeito("relatorio-mudo")
        self.assertTrue(entrega.coletar("pod-1"))
        self.assertTrue(trabalho.relatorio_na_vps("home-t1"))

    def test_05_relatorio_que_ainda_nao_existe_nao_e_falha(self):
        os.remove(self.onde("pod/crew-state/home-t1/report.md"))
        self.assertTrue(entrega.coletar("pod-1"))

    def test_07_push_que_falhou_e_tentado_de_novo(self):
        self.assertTrue(entrega.salvar("pod-1") and entrega.coletar("pod-1"))
        meta = trabalho.do_pod("pod-1")[0]
        self.git("vps", "remote", "set-url", "--push", "origin", self.onde("nao-existe"))
        self.assertFalse(entrega.publicar("pod-1", meta))
        self.assertEqual(self.na_origem("pi/t1"), "")
        self.assertIn("o push falhou", self.avisos[-1])
        self.git("vps", "remote", "set-url", "--push", "origin", self.onde("origem"))
        self.assertTrue(entrega.publicar("pod-1", meta))
        self.assertEqual(self.na_origem("pi/t1"), "pi/t1")
        self.assertIn("home-t1", base.ler()["publicadas"])

    def test_08_uma_pasta_quebrada_aparece_e_as_outras_sao_salvas(self):
        os.makedirs(self.onde("pod/worktrees/a-quebrada"))
        self.assertFalse(entrega.salvar("pod-1"))
        self.assertIn("WIP", self.git("pod/worktrees/home-repo-t1", "log", "-1", "--format=%s"))
        os.rmdir(self.onde("pod/worktrees/a-quebrada"))
        self.assertTrue(entrega.salvar("pod-1"))


class EmDobro(CasoComPod):
    def test_03_queda_antes_de_anotar_adota_o_agente(self):
        self.mudar_tarefa(estado="abrindo", reservada=0)
        trabalho.soltar_as_reservas()
        self.assertEqual((self.tarefa()["estado"], self.tarefa()["worker"]), ("aberta", "home-t1"))
        self.assertIn("não abri outro", self.avisos[-1])

    def test_03_abertura_que_falhou_no_fim_adota_o_agente(self):
        self.mudar_tarefa(estado="espera")
        with mock.patch.object(trabalho, "abrir", side_effect=VENCEU):
            trabalho.abrir_a_proxima("pod-1", True)
        self.assertEqual((self.tarefa()["estado"], self.tarefa().get("repetida")), ("aberta", None))

    def test_03_agente_na_fila_do_crew_tambem_e_adotado(self):
        self.agente("home-t1", closed="sim")
        self.fila = {"home-t1"}
        self.mudar_tarefa(estado="abrindo", reservada=0)
        trabalho.soltar_as_reservas()
        self.assertEqual(self.tarefa()["estado"], "aberta")

    def test_03_sem_ler_a_fila_nao_abre_outro(self):
        self.mudar_tarefa(estado="abrindo", reservada=0)
        with mock.patch.object(trabalho, "crew", return_value=dict(ok=False, error="mudo")):
            trabalho.soltar_as_reservas()
        self.assertEqual(self.tarefa()["estado"], "abrindo")
        self.assertIn("não sei se o agente abriu", self.avisos[-1])

    def test_falha_ao_abrir_sem_agente_volta_para_a_fila(self):
        self.agente("home-t1", closed="sim")
        self.mudar_tarefa(estado="espera")
        with mock.patch.object(trabalho, "abrir", return_value=dict(estado="falhou", motivo="sem painel")):
            self.assertFalse(trabalho.abrir_a_proxima("pod-1", True))
        self.assertEqual((self.tarefa()["estado"], self.tarefa()["repetida"]), ("espera", 1))

    def test_a_rodada_solta_as_reservas(self):
        with mock.patch.object(trabalho, "soltar_as_reservas") as soltar, mock.patch.object(pods, "cuidar"), mock.patch.object(base, "gasto", return_value=0):
            pods.andar()
        soltar.assert_called_once()

    def test_evento_antigo_nao_conta_como_falha_ao_abrir(self):
        self.escrever("estado-do-crew/events.jsonl", json.dumps(dict(at="2026-01-01T00:00:00+00:00", kind="spawn_failed", worker="home-t1", error="velho")) + "\n")
        antigo = 1767225600
        self.assertEqual(trabalho.falha_ao_abrir("home-t1", antigo), "velho")
        self.assertIsNone(trabalho.falha_ao_abrir("home-t1", antigo + 60))

    def test_10_relatorio_de_antes_nao_da_a_tarefa_por_pronta(self):
        os.makedirs(base.caminho("relatorios"))
        velho = base.caminho("relatorios/home-t1.md")
        with open(velho, "w", encoding="utf-8") as f:
            f.write("de outra vez")
        os.utime(velho, (500, 500))
        with mock.patch.object(trabalho, "mortos", return_value={"home-t1"}):
            trabalho.acertar_as_abertas("pod-1", trabalho.do_pod("pod-1"), set())
        self.assertEqual(self.tarefa()["estado"], "espera")
        self.assertIn("caiu sem relatório", self.tarefa()["motivo"])


class Ligar(Caso):
    def test_04_github_sem_resposta_deixa_a_tarefa_em_espera(self):
        for resposta in (dict(side_effect=VENCEU), dict(return_value=subprocess.CompletedProcess([], 128, "", "sem rede"))):
            with mock.patch.object(subprocess, "run", **resposta), mock.patch.object(trabalho, "crew") as crew:
                self.assertEqual(ABRIR(TAREFA, "pod-1", False)["estado"], "espera")
            crew.assert_not_called()

    def test_ocioso_apaga_mesmo_que_o_aviso_nao_saia(self):
        self.ligar("--sim-do-dono")
        with base.mudar() as estado:
            estado["util"] = time.time() - pods.OCIOSO_SEGUNDOS - 1
        with mock.patch.object(base, "avisar", side_effect=VENCEU), mock.patch.object(entrega, "despedir", return_value=True), self.assertRaises(subprocess.TimeoutExpired):
            pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_aviso_que_vence_o_prazo_nao_derruba_a_rodada(self):
        with mock.patch.object(subprocess, "run", side_effect=VENCEU):
            AVISAR("oi")
        with open(base.caminho("pods.log"), encoding="utf-8") as f:
            self.assertIn("o aviso não chegou ao chief", f.read())

    def test_09_ligar_depois_de_apagar_mantem_o_que_nao_rodou(self):
        self.ligar("--sim-do-dono")
        with base.mudar() as estado:
            estado["tarefas"] = [dict(TAREFA, tarefa="na-espera", estado="espera"), dict(TAREFA, tarefa="cortada", estado="aberta", pod="pod-1", worker="pm-cortada", desde=1.0),
                                 dict(TAREFA, tarefa="feita", estado="pronta")]
        pods.main(["desligar", "--sem-puxar"])
        with mock.patch.object(trabalho, "crew", return_value=dict(ok=True, fila=[])), mock.patch.object(base, "avisar") as avisar:
            self.ligar("--sim-do-dono")
        estados = {t["tarefa"]: t["estado"] for t in base.ler()["tarefas"]}
        self.assertEqual({nome: estados.get(nome) for nome in ("na-espera", "cortada", "feita")}, {"na-espera": "espera", "cortada": "falhou", "feita": None})
        self.assertIn("cortada", " ".join(str(chamada) for chamada in avisar.call_args_list))

    def test_11_runpod_muda_na_criacao_e_ligar_de_novo_continua(self):
        criar = self.api.criar

        def criou_mas_nao_respondeu(*args):
            criar(*args)
            raise OSError("sem resposta")

        for falha in (criou_mas_nao_respondeu, OSError("sem rede"), api.Recusado(503, "fora")):
            with self.subTest(repr(falha)):
                with mock.patch.object(api, "criar", side_effect=falha), self.assertRaisesRegex(SystemExit, "continua de onde parou"):
                    self.ligar("--sim-do-dono")
                self.ligar("--sim-do-dono")
                self.assertEqual((len(self.api.pods), all(p.get("id") for p in base.vivos(base.ler()).values())), (2, True))
                pods.main(["desligar", "--sem-puxar"])

    def test_12_a_cota_que_enche_de_novo_avisa_de_novo(self):
        with mock.patch.dict(os.environ, CREW_STATE_DIR=self.pasta.name), mock.patch.object(base, "avisar") as avisar:
            for usado, avisos in ((86, 1), (87, 1), (3, 1), (88, 2)):
                with open(self.pasta.name + "/_cota.json", "w", encoding="utf-8") as f:
                    json.dump(dict(status="allowed", janelas={"7d": dict(usado=usado)}), f)
                trabalho.cota_fechada()
                self.assertEqual(avisar.call_count, avisos)


class Gravacoes(Caso):
    def test_06_vps_e_pod_juntos_nao_perdem_registro_de_revisao(self):
        codigo = DO_LIVRO % (os.path.dirname(base.AQUI), base.AQUI)
        with tempfile.TemporaryDirectory() as estado:
            juntos = [subprocess.Popen([sys.executable, "-c", codigo, quem], env=dict(os.environ, CREW_STATE_DIR=estado)) for quem in ("vps", "pod-a", "pod-b")]
            self.assertEqual([p.wait(60) for p in juntos], [0, 0, 0])
            with open(os.path.join(estado, "_revisoes.json"), encoding="utf-8") as f:
                self.assertEqual(len(json.load(f)), 120)

    def test_o_respiro_curto_vale_na_fila_de_verdade(self):
        codigo = DA_FILA % (os.path.dirname(base.AQUI), base.AQUI)
        with tempfile.TemporaryDirectory() as estado:
            feito = subprocess.run([sys.executable, "-c", codigo], env=dict(os.environ, CREW_STATE_DIR=estado), capture_output=True, text=True, check=False)
        self.assertEqual(feito.stdout, json.dumps([[], ["novo"], fila_dos_pods.ABERTAS_JUNTAS]), feito.stderr[-300:])

    def test_queda_no_meio_da_gravacao_nao_estraga_o_estado(self):
        with base.mudar() as estado:
            estado["gasto_anterior"] = 1.5

        def cair(_, arquivo, **__):
            arquivo.write("{")
            raise OSError("disco cheio")

        with mock.patch.object(json, "dump", side_effect=cair), self.assertRaises(OSError), base.mudar():
            pass
        self.assertEqual(base.ler()["gasto_anterior"], 1.5)

    def test_a_copia_do_relogio_roda_sozinha(self):
        relogio.ligar_o_relogio()
        feito = subprocess.run([sys.executable, "-I", base.caminho("codigo/pods.py"), "ver"], env=dict(os.environ, PODS_DIR=base.PASTA), capture_output=True, text=True, check=False)
        self.assertEqual(feito.returncode, 0, feito.stderr[-300:])


if __name__ == "__main__":
    unittest.main()
