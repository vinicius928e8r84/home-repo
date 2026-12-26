import datetime
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import api  # noqa: E402
import base  # noqa: E402
import entrega  # noqa: E402
import escada  # noqa: E402
import pods  # noqa: E402
import relogio  # noqa: E402
from apoio_de_teste import TOKEN, Caso  # noqa: E402


class Pods(Caso):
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
        with mock.patch.object(entrega, "despedir", side_effect=AssertionError("esperou o pod")), mock.patch("time.time", return_value=fim):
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
        entrega.coletar.assert_called()
        self.assertEqual(self.api.pods, {})

    def test_sem_conseguir_puxar_espera_ate_a_hora(self):
        fim = self.ligar("--sim-do-dono")
        self.instalados()
        with mock.patch.object(entrega, "coletar", side_effect=OSError("mudo")):
            with mock.patch("time.time", return_value=fim - 150):
                pods.andar()
            self.assertEqual(len(self.api.pods), 2)
            with mock.patch("time.time", return_value=fim):
                pods.andar()
        self.assertEqual(self.api.pods, {})

    def esvaziando(self, trabalhando, rodadas, desde=-1):
        self.ligar("--sim-do-dono")
        with base.mudar() as estado:
            estado["esvaziar"] = time.time() + desde
        with mock.patch.object(entrega, "despedir", return_value=True) as despedir:
            for _ in range(rodadas):
                for nome in list(base.vivos(base.ler())):
                    pods.esvaziar(nome, trabalhando.get(nome, set()), time.time())
        return despedir

    def test_esvaziar_apaga_so_a_maquina_sem_agente(self):
        self.esvaziando({"pod-1": {"pm-x"}}, 3)
        self.assertEqual(list(base.vivos(base.ler())), ["pod-1"])

    def test_esvaziar_espera_duas_rodadas_e_a_hora(self):
        self.esvaziando({}, 1)
        self.assertEqual(len(self.api.pods), 2)

    def test_antes_da_hora_nao_esvazia(self):
        self.esvaziando({}, 5, desde=600)
        self.assertEqual(len(self.api.pods), 2)

    def test_sem_salvar_nao_apaga(self):
        self.ligar("--sim-do-dono")
        with base.mudar() as estado:
            estado["esvaziar"] = 1
        with mock.patch.object(entrega, "despedir", return_value=False):
            for _ in range(4):
                pods.esvaziar("pod-1", set(), time.time())
        self.assertEqual(len(self.api.pods), 2)

    def test_desligar_so_apaga_o_que_puxou(self):
        self.ligar("--sim-do-dono")
        self.instalados()
        with mock.patch.object(entrega, "coletar", return_value=False):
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
            with mock.patch("time.time", return_value=nasceu + 3 * 3600 + 400), mock.patch.object(entrega, "despedir", side_effect=AssertionError("esperou")):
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
                with base.trancado("andar.lock"), mock.patch.object(entrega, "despedir", side_effect=AssertionError("esperou")):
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

    def test_api_recusa_pedido_fora_da_lista(self):
        for metodo, caminho in (("POST", "v2/pods/x/start"), ("PUT", "v2/account/ssh-keys"), ("DELETE", "v2/pods")):
            with self.assertRaises(ValueError):
                api.pedir(metodo, caminho)


if __name__ == "__main__":
    unittest.main()
