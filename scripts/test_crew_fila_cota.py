import json
import os
import types

from scripts.test_crew_fila import SEM_MEMORIA, FilaCase


class QuandoACotaEstaPertoDoLimite(FilaCase):
    def fila_com(self, **tarefas):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        for task, tipo in tarefas.items():
            self.spawn(task, type=tipo)
        self.recursos()

    def ler_quota_axi(self, horas, semana):
        cota = self.crew.module("crew_cota")
        janelas = [dict(id="five_hour", percentUsed=horas), dict(id="seven_day", percentRemaining=100 - semana)]
        leitura = cota.da_leitura(dict(providers=[dict(provider="claude", windows=janelas)]))
        cota.gravar(cota.arquivo(), leitura)
        return leitura

    def test_quota_axi_avisa_por_janela_e_prevalece_a_mais_usada(self):
        for uso, esperado in [(89, "allowed"), (90, "allowed_warning"), (100, "rejected")]:
            with self.subTest(uso=uso):
                leitura = self.ler_quota_axi(uso, 50)
                self.assertEqual(leitura["status"], esperado)
                self.assertEqual(leitura["janelas"]["5h"]["status"], esperado)
                self.assertEqual(leitura["janelas"]["7d"]["status"], "allowed")

    def test_quota_axi_a_98_por_cento_so_abre_revisao_com_claude(self):
        leitura = self.ler_quota_axi(50, 98)
        self.assertEqual(leitura["janelas"]["7d"]["status"], "allowed_warning")
        self.assertTrue(self.spawn(type="implement", model="opus")["queued"])
        self.assertNotIn("queued", self.spawn("revisar", type="review", model="opus"))

    def test_quota_axi_a_50_por_cento_abre_implement_com_claude(self):
        self.ler_quota_axi(50, 50)
        self.assertNotIn("queued", self.spawn(type="implement", model="opus"))

    def test_perto_do_limite_so_merge_e_revisao_abrem(self):
        self.cota("allowed_warning")
        self.fila_com(feature="implement", juntar="merge")
        self.watch()
        self.assertEqual(self.abertos(), ["t-juntar"])
        self.watch()
        self.assertEqual(self.abertos(), ["t-juntar"])
        self.assertIn("cota perto do limite", self.fila()[0]["espera"])

    def test_plan_e_implement_esperam_mas_revisao_abre(self):
        self.fila_com(planejar="plan", construir="implement", revisar="review")
        self.cota("allowed_warning")
        self.watch(3)
        self.assertEqual(self.abertos(), ["t-revisar"])

    def test_o_dono_libera_o_resto(self):
        self.fila_com(feature="implement")
        self.cota("allowed_warning")
        self.watch()
        self.assertEqual(self.abertos(), [])
        self.fila(liberar="t-feature")
        self.watch()
        self.assertEqual(self.abertos(), ["t-feature"])

    def test_liberar_um_nome_que_nao_esta_na_fila_diz_o_erro(self):
        with self.assertRaises(self.crew.Fail) as erro:
            self.fila(liberar="nao-existe")
        self.assertEqual(erro.exception.step, "fila")

    def test_no_limite_tudo_espera_o_reset(self):
        self.cota("rejected", extra="rejected")
        self.fila_com(feature="implement", juntar="merge")
        self.watch(2)
        self.assertEqual(self.abertos(), [])
        self.assertIn("cota no limite", self.fila()[0]["espera"])

    def test_no_limite_com_extra_usage_a_fila_anda(self):
        self.fila_com(feature="implement")
        self.cota("rejected", extra="allowed")
        self.watch()
        self.assertEqual(self.abertos(), ["t-feature"])

    def test_cota_velha_nao_segura_ninguem(self):
        self.fila_com(feature="implement")
        self.cota("rejected", extra="rejected")
        caminho = os.path.join(self.state, "_cota.json")
        with open(caminho, encoding="utf-8") as f:
            leitura = json.load(f)
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(dict(leitura, at="2020-01-01T00:00:00Z"), f)
        self.watch()
        self.assertEqual(self.abertos(), ["t-feature"])

    def test_cota_do_claude_nao_segura_worker_de_outro_provedor(self):
        fila = self.crew.module("crew_fila")
        for status in ("allowed_warning", "rejected"):
            self.cota(status, extra="rejected")
            for modelo in ("agy/gemini-3-pro", "openai-codex/gpt-5:high"):
                with self.subTest(status=status, modelo=modelo):
                    pedido = types.SimpleNamespace(type="implement", model=modelo)
                    self.assertIsNone(fila.motivo_da_cota("implement", False, pedido))
        pedido = types.SimpleNamespace(type="implement", model=None)
        self.assertIn("cota no limite", fila.motivo_da_cota("implement", False, pedido))

    def test_cota_ilegivel_segura_claude_e_libera_outros_provedores(self):
        fila = self.crew.module("crew_fila")
        for conteudo in ("{", "{}"):
            with open(os.path.join(self.state, "_cota.json"), "w", encoding="utf-8") as f:
                f.write(conteudo)
            with self.subTest(conteudo=conteudo):
                claude = types.SimpleNamespace(type="implement", model=None)
                self.assertIn("ilegível", fila.motivo_da_cota("implement", False, claude))
                for modelo in ("agy/gemini-3-pro", "openai-codex/gpt-5:high"):
                    self.assertIsNone(fila.motivo_da_cota("implement", False, types.SimpleNamespace(type="implement", model=modelo)))

    def test_cota_do_claude_segura_worker_claude_mesmo_com_modelo_pedido(self):
        self.cota("allowed_warning")
        self.assertTrue(self.spawn(type="implement", model="opus")["queued"])

    def test_aviso_da_fila_acorda_em_15_minutos(self):
        self.assertEqual(self.crew.module("crew_fila").ACORDA_APOS_MINUTOS, 15)

    def test_o_spawn_com_a_cota_perto_do_limite_entra_na_fila(self):
        self.cota("allowed_warning")
        self.assertTrue(self.spawn(type="implement")["queued"])
        self.assertNotIn("queued", self.spawn("juntar", type="merge"))
