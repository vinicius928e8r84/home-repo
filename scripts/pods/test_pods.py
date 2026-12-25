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
import api  # noqa: E402
import base  # noqa: E402
import escada  # noqa: E402
import pods  # noqa: E402
import relogio  # noqa: E402
import trabalho  # noqa: E402

ABRIR = trabalho.abrir
TOKEN = "sk-ant-oat01-" + "x" * 30
TAREFA = dict(repo="PerpetualMiner", tarefa="conserto-x", tipo="implement", triagem="fazer: teste", pedido="p", pronto="d")


class Falsa:
    def __init__(self):
        self.pods, self.criados, self.quebrada, self.preco, self.estoque = {}, 0, False, 0.48, None

    def criar(self, corpo, unica):
        maquina = (corpo["cpu"]["id"], corpo["cpu"]["vcpuCount"])
        if self.estoque is not None and self.estoque.get(maquina, 0) <= 0:
            raise api.Recusado(400, "There are no longer any instances available with the requested specifications.")
        if self.estoque is not None:
            self.estoque[maquina] -= 1
        self.criados += 1
        self.pods[unica] = dict(id=unica, name=corpo["name"], status="RUNNING", cost=self.preco)
        return self.pods[unica]

    def apagar(self, pod):
        if self.quebrada:
            raise OSError("sem rede")
        self.pods.pop(pod, None)
        return True

    def nossos(self):
        return list(self.pods.values())


class Pods(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.api = Falsa()
        self.saldo = 10
        self.acordar = mock.patch.object(pods, "acordar")
        trocas = [mock.patch.object(base, "PASTA", self.pasta.name), mock.patch.object(pods, "SSH_DO_DONO", self.pasta.name + "/config"),
                  mock.patch.dict(os.environ, PODS_SEM_RELOGIO="1"), mock.patch.object(base, "avisar", base.anotar),
                  mock.patch.object(api, "saldo", lambda: self.saldo), mock.patch.object(api, "preco", lambda *_: 0.48), mock.patch.object(pods, "instalar"),
                  mock.patch.object(base, "deu_certo", return_value=True), mock.patch.object(trabalho, "coletar", return_value=True),
                  mock.patch.object(base, "SEGREDO", self.pasta.name + "/segredo"), mock.patch.object(pods, "segredo_vale", return_value=True),
                  self.acordar, mock.patch.object(trabalho, "abrir", return_value=dict(estado="espera", motivo="cota")), mock.patch("builtins.print"), mock.patch("os.fsync"), mock.patch.object(escada, "ESPERA", 0)]
        trocas += [mock.patch.object(api, nome, getattr(self.api, nome)) for nome in ("criar", "apagar", "nossos")]
        for troca in trocas:
            troca.start()
            self.addCleanup(mock.patch.stopall if troca is self.acordar else troca.stop)
        with open(base.SEGREDO, "w", encoding="utf-8") as f:
            f.write(TOKEN)
        with open(self.pasta.name + "/t.json", "w", encoding="utf-8") as f:
            json.dump([TAREFA], f)

    def ligar(self, *extra):
        fim = time.time() + 6 * 3600
        with mock.patch.object(pods, "fim_de", return_value=fim):
            pods.main(["ligar", self.pasta.name + "/t.json", *extra])
        return fim

    def test_sem_o_sim_do_dono_nada_nasce(self):
        with self.assertRaises(SystemExit):
            self.ligar()
        self.assertEqual(self.api.criados, 0)

    def test_sem_saldo_nada_nasce(self):
        self.saldo = -0.02
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono")
        self.assertEqual(self.api.criados, 0)

    def test_com_nove_dolares_gastos_nada_nasce(self):
        with base.mudar() as estado:
            estado["gasto_anterior"] = 9.0
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono")
        self.assertEqual(self.api.criados, 0)

    def test_ligar_duas_vezes_nao_duplica(self):
        self.ligar("--sim-do-dono")
        self.ligar("--sim-do-dono")
        self.assertEqual(self.api.criados, 2)

    def test_na_hora_apaga_sem_esperar_o_pod(self):
        fim = self.ligar("--sim-do-dono")
        with mock.patch.object(trabalho, "despedir", side_effect=AssertionError("esperou o pod")), mock.patch("time.time", return_value=fim):
            pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_no_teto_apaga(self):
        self.ligar("--sim-do-dono")
        with base.mudar() as estado:
            estado["gasto_anterior"] = 9.0
        pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_dez_minutos_antes_puxa_e_apaga(self):
        fim = self.ligar("--sim-do-dono")
        with mock.patch("time.time", return_value=fim - 599):
            pods.andar()
        trabalho.coletar.assert_called()
        self.assertEqual(self.api.pods, {})

    def test_sem_conseguir_puxar_espera_ate_a_hora(self):
        fim = self.ligar("--sim-do-dono")
        with mock.patch.object(trabalho, "coletar", side_effect=OSError("mudo")):
            with mock.patch("time.time", return_value=fim - 500):
                pods.andar()
            self.assertEqual(len(self.api.pods), 2)
            with mock.patch("time.time", return_value=fim):
                pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_desligar_so_apaga_o_que_puxou(self):
        self.ligar("--sim-do-dono")
        with mock.patch.object(trabalho, "coletar", return_value=False):
            with self.assertRaises(SystemExit):
                pods.main(["desligar"])
            self.assertEqual(len(self.api.pods), 2)
            pods.main(["desligar", "--sem-puxar"])
        self.assertEqual(self.api.pods, {})

    def test_login_recusado_nao_cria_nada(self):
        with mock.patch.object(pods, "segredo_vale", return_value=False), self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono")
        self.assertEqual(self.api.criados, 0)

    def test_sem_login_instala_e_espera(self):
        os.remove(base.SEGREDO)
        self.ligar("--sim-do-dono")
        pods.andar()
        pods.acordar.assert_not_called()
        self.assertEqual(self.api.criados, 2)

    def test_entrar_guarda_so_para_o_dono_e_nao_mostra(self):
        os.remove(base.SEGREDO)
        with mock.patch.object(subprocess, "run"), mock.patch("getpass.getpass", return_value=TOKEN[:20] + "\n" + TOKEN[20:] + " "):
            pods.main(["entrar"])
        self.assertEqual(os.stat(base.SEGREDO).st_mode & 0o777, 0o600)
        self.assertEqual(base.segredo(), TOKEN)
        self.assertNotIn(TOKEN, str(print.call_args_list))

    def test_token_ruim_nao_e_guardado(self):
        with mock.patch.object(subprocess, "run"), mock.patch("getpass.getpass", return_value="sk-ant-api03-" + "x" * 30), self.assertRaises(SystemExit):
            pods.main(["entrar"])
        self.assertEqual(base.segredo(), TOKEN)

    def test_o_segredo_vai_pela_entrada_e_nunca_no_comando(self):
        self.acordar.stop()
        with base.mudar() as estado:
            estado["fim"] = time.time() + 3600
        with mock.patch.object(base, "deu_certo", return_value=False), mock.patch.object(base, "no_pod", return_value=subprocess.CompletedProcess([], 0)) as no_pod:
            pods.acordar("pod-1")
        self.assertNotIn(TOKEN, no_pod.call_args.args[1])
        self.assertEqual(no_pod.call_args.args[3], TOKEN + "\n")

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

    def test_se_nao_apagou_tenta_de_novo(self):
        fim = self.ligar("--sim-do-dono")
        self.api.quebrada = True
        with mock.patch("time.time", return_value=fim), mock.patch.object(relogio, "desligar_o_relogio") as desligar:
            pods.andar()
            desligar.assert_not_called()
            self.api.quebrada = False
            pods.andar()
            desligar.assert_called()
        self.assertEqual(self.api.pods, {})

    def test_sem_login_acaba_sozinho(self):
        self.ligar("--sim-do-dono")
        with mock.patch("time.time", return_value=time.time() + pods.OCIOSO_SEGUNDOS + 5):
            pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_pod_sem_ficha_e_apagado(self):
        self.api.pods["perdido"] = dict(id="perdido", name=api.PREFIXO + "pod-1")
        pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_gasto_conta_os_dois_e_o_disco(self):
        self.ligar("--sim-do-dono")
        nascidos = [p["criado"] for p in base.ler()["pods"].values()]
        self.assertAlmostEqual(base.gasto(base.ler(), sum(nascidos) / 2 + 3600), 2 * (0.48 + 40 * 0.10 / 730), places=3)

    def test_saldo_subindo_no_meio_nao_muda_o_teto(self):
        self.ligar("--sim-do-dono")
        nasceu = time.time()
        with mock.patch.object(api, "saldo", side_effect=AssertionError("olhou o saldo")), mock.patch.object(pods, "cuidar"):
            with base.mudar() as estado:
                estado.update(gasto_anterior=6.0, fim=nasceu + 8 * 3600, util=nasceu + 8 * 3600)
            with mock.patch("time.time", return_value=nasceu + 2 * 3600):
                pods.andar()
            self.assertEqual(len(self.api.pods), 2)
            with mock.patch("time.time", return_value=nasceu + 3 * 3600 + 400), mock.patch.object(trabalho, "despedir", side_effect=AssertionError("esperou")):
                pods.andar()
        self.assertEqual(self.api.pods, {})

    def test_com_o_vigia_morto_a_runpod_para_antes_do_teto(self):
        with base.mudar() as estado:
            estado["gasto_anterior"] = 6.0
        self.ligar("--sim-do-dono")
        for pod in base.ler()["pods"].values():
            parada = datetime.datetime.fromisoformat(pod["corpo"]["stopAt"]).timestamp()
            self.assertLess(base.gasto(base.ler(), parada), base.TETO)
            self.assertGreater(base.gasto(base.ler(), parada), base.RECUSA)

    def test_puxar_travado_nao_segura_a_morte(self):
        for campo, valor in (("fim", time.time() - 1), ("gasto_anterior", 9.0)):
            with self.subTest(campo):
                self.ligar("--sim-do-dono")
                pods.matar()
                self.assertEqual(len(self.api.pods), 2)
                with base.mudar() as estado:
                    antes = estado[campo]
                    estado[campo] = valor
                with base.trancado("andar.lock"), mock.patch.object(trabalho, "despedir", side_effect=AssertionError("esperou")):
                    pods.matar()
                self.assertEqual(self.api.pods, {})
                with base.mudar() as estado:
                    estado[campo] = antes

    def test_vigia_que_volta_tarde_apaga_na_primeira_rodada(self):
        fim = self.ligar("--sim-do-dono")
        with mock.patch("time.time", return_value=fim + 9000):
            pods.main(["andar"])
        self.assertEqual(self.api.pods, {})

    def test_custo_da_api_vale_quando_e_maior(self):
        with mock.patch.object(self.api, "preco", 0.9):
            self.ligar("--sim-do-dono")
        self.assertEqual({p["preco"] for p in base.ler()["pods"].values()}, {0.9})

    def test_junta_a_segunda_maquina_se_couber_no_limite(self):
        self.ligar("--sim-do-dono", "--pods", "1")
        with base.mudar() as estado:
            estado["gasto_anterior"] = 5.0
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono", "--pods", "2")
        with base.mudar() as estado:
            estado["gasto_anterior"] = 0.0
        self.ligar("--sim-do-dono", "--pods", "2")
        self.assertEqual(self.api.criados, 2)
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono", "--pods", "1")

    def maquinas(self):
        return {nome: (p["corpo"]["cpu"]["id"], p["nucleos"]) for nome, p in base.vivos(base.ler()).items()}

    def test_sem_estoque_desce_a_escada(self):
        self.api.estoque = {("cpu3c", 16): 1, ("cpu3g", 16): 1}
        self.ligar("--sim-do-dono")
        self.assertEqual(self.maquinas(), {"pod-1": ("cpu3c", 16), "pod-2": ("cpu3g", 16)})

    def test_sem_maquina_de_16_liga_pares_de_8(self):
        self.api.estoque = {("cpu3c", 8): 4}
        self.ligar("--sim-do-dono")
        self.ligar("--sim-do-dono")
        self.assertEqual(set(self.maquinas()), {"pod-1", "pod-1b", "pod-2", "pod-2b"})
        self.assertEqual(self.api.criados, 4)
        self.assertEqual({p["corpo"]["cloud"] for p in base.ler()["pods"].values()}, {"SECURE"})

    def test_sem_nenhum_estoque_nada_fica_na_conta(self):
        self.api.estoque = {}
        with self.assertRaises(SystemExit):
            self.ligar("--sim-do-dono")
        self.assertEqual(base.vivos(base.ler()), {})

    def test_degrau_caro_que_nao_cabe_no_teto_e_pulado(self):
        self.api.estoque = {("cpu3c", 16): 1, ("cpu3g", 16): 1, ("cpu3c", 8): 2}
        precos = {"cpu3c": 0.03, "cpu5c": 0.035, "cpu3g": 0.3, "cpu5g": 0.3}
        with mock.patch.object(api, "preco", lambda sabor, nucleos: precos[sabor] * nucleos):
            self.ligar("--sim-do-dono")
        self.assertEqual(self.maquinas(), {"pod-1": ("cpu3c", 16), "pod-2": ("cpu3c", 8), "pod-2b": ("cpu3c", 8)})

    def test_outra_recusa_nao_desce_a_escada(self):
        with mock.patch.object(api, "criar", side_effect=api.Recusado(403, "não")) as criar, self.assertRaises(api.Recusado):
            self.ligar("--sim-do-dono")
        self.assertEqual(criar.call_count, 1)

    def test_pod_ligado_pelo_codigo_antigo_aceita_companhia(self):
        self.ligar("--sim-do-dono", "--pods", "1")
        with base.mudar() as estado:
            for campo in ("parada", "nucleos"):
                estado["pods"]["pod-1"].pop(campo)
        self.ligar("--sim-do-dono")
        self.assertEqual(set(base.vivos(base.ler())), {"pod-1", "pod-2"})

    def test_corpo_so_leva_a_chave_publica(self):
        corpo = escada.corpo_do_pod("pod-1", "ssh-ed25519 AAAA", time.time() + 3600)
        self.assertEqual(corpo["env"], dict(CHAVE_PUBLICA="ssh-ed25519 AAAA"))
        self.assertEqual((corpo["cloud"], corpo["ports"], corpo["cpu"]), ("SECURE", ["22/tcp"], dict(id="cpu3c", vcpuCount=16)))
        self.assertIn("stopAt", corpo)

    def test_ssh_do_dono_volta_ao_que_era(self):
        with open(pods.SSH_DO_DONO, "w", encoding="utf-8") as f:
            f.write("Host vps\n")
        pods.incluir_no_ssh(True)
        pods.incluir_no_ssh(True)
        with open(pods.SSH_DO_DONO, encoding="utf-8") as f:
            self.assertEqual(f.read(), pods.LINHA_INCLUDE + "Host vps\n")
        pods.incluir_no_ssh(False)
        with open(pods.SSH_DO_DONO, encoding="utf-8") as f:
            self.assertEqual(f.read(), "Host vps\n")

    def test_na_espera_do_crew_a_tarefa_nao_entra_na_fila_dele(self):
        with mock.patch.object(trabalho, "branch_ja_existe", return_value=False), mock.patch.object(trabalho, "crew", return_value=dict(ok=True, queued=True, espera="respiro")) as crew:
            self.assertEqual(ABRIR(TAREFA, "pod-1", False)["estado"], "espera")
        self.assertEqual(crew.call_count, 1)

    def test_branch_que_ja_existe_e_recusada(self):
        achou = subprocess.CompletedProcess([], 0, "abc refs/heads/pi/conserto-x\n", "")
        with mock.patch.object(subprocess, "run", return_value=achou), mock.patch.object(trabalho, "crew") as crew:
            self.assertEqual(ABRIR(TAREFA, "pod-1", False)["estado"], "recusada")
        crew.assert_not_called()

    def test_api_recusa_pedido_fora_da_lista(self):
        for metodo, caminho in (("POST", "v2/pods/x/start"), ("PUT", "v2/account/ssh-keys"), ("DELETE", "v2/pods")):
            with self.assertRaises(ValueError):
                api.pedir(metodo, caminho)


if __name__ == "__main__":
    unittest.main()
