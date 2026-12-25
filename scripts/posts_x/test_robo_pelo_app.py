import json
import subprocess
import threading
import unittest
from datetime import datetime, timedelta
from unittest import mock

from scripts.posts_x import app, fila, marcar, marcas_do_robo, publicar, revisar, robo_pc, saiu, site, sonda_pc
from scripts.posts_x.test_caminhos_e_checks import DoApp
from scripts.posts_x.veredito_do_robo import NADA_FEITO

LANCAR, RUN = robo_pc.lancar, subprocess.run
PARTES = [f"https://x.com/fromvinicius/status/{n}" for n in (111, 222)]
SAIU = f"SAIU: 2 de 2 no ar. parte 1: {PARTES[0]}; parte 2: {PARTES[1]}"
USANDO = f"ESPERA: ele mexeu no PC há 3 s\n{NADA_FEITO}"
FALSO = """import sys
from pathlib import Path
aqui = Path(__file__).parent
with open(aqui / "chamadas.txt", "a") as anotado:
    anotado.write(" ".join(sys.argv[1:]) + "\\n")
respostas = (aqui / "resposta.txt").read_text().split("\\n=\\n")
feitas = len((aqui / "chamadas.txt").read_text().splitlines())
print(respostas[min(feitas, len(respostas)) - 1])
"""


class ComRobo(DoApp):
    def setUp(self):
        super().setUp()
        self.robo = self.pasta / robo_pc.SIMULADO
        (self.robo / "postar.py").write_text(FALSO, encoding="utf-8")
        (self.robo / "partes.py").write_text('print("selo-do-robo []")\n', encoding="utf-8")
        self.responde(SAIU)
        self.lancados = []
        vps = mock.Mock(side_effect=AssertionError("o robô da VPS foi chamado"))
        for alvo, nome, novo in ((robo_pc, "lancar", self.lancar), (site, "Site", vps)):
            remendo = mock.patch.object(alvo, nome, novo)
            remendo.start()
            self.addCleanup(remendo.stop)

    def lancar(self, _, numero):
        self.lancados.append(numero)
        return True

    def responde(self, *saidas):
        (self.robo / "resposta.txt").write_text("\n=\n".join(saidas), encoding="utf-8")

    def chamadas(self):
        arquivo = self.robo / "chamadas.txt"
        return arquivo.read_text(encoding="utf-8").splitlines() if arquivo.exists() else []

    def tocar(self, **mais):
        return self.pedir("agora", caminho="site", **mais)

    def marcar_robo(self, hora="12:00", dias=1, **mais):
        dia = marcar.agora_no_fuso(self.pasta) + timedelta(days=dias)
        return self.pedir("agendar", caminho="site", dia=f"{dia:%Y-%m-%d}", hora=hora, **mais)

    def rodar(self, **mais):
        robo_pc.rodar(self.pasta, "a", intervalo=0, **mais)
        return self.dados()["robo"]


def anotar_na_barra(pasta, frase):
    notas = pasta / "notas.jsonl"
    nota = {"tipo": "nota", "evento": frase, "texto": frase, "ponto": {"versao": "a@1"}}
    notas.write_text(json.dumps(nota) + "\n", encoding="utf-8")
    (pasta / "barra.json").write_text(json.dumps({"notas": str(notas)}), encoding="utf-8")


class CancelarEMarcar(ComRobo):
    def test_cancelar_no_meio_da_troca_de_hora_espera_e_nao_deixa_marcado(self):
        self.marcar_robo()
        dentro, solta = threading.Event(), threading.Event()
        selo = robo_pc._selo_do_robo

        def demorado(*args):
            dentro.set()
            solta.wait(10)
            return selo(*args)

        with mock.patch.object(robo_pc, "_selo_do_robo", demorado):
            troca = threading.Thread(target=self.marcar_robo, args=("13:00",))
            troca.start()
            self.assertTrue(dentro.wait(10))
            cancela = threading.Thread(target=self.pedir, args=("tirar",))
            cancela.start()
            cancela.join(0.5)
            self.assertTrue(cancela.is_alive())
            solta.set()
            troca.join(10)
            cancela.join(10)
        self.assertEqual(marcas_do_robo.ler(self.pasta), {})

    def test_pedido_cancelado_trocado_ou_anulado_nao_volta(self):
        self.marcar_robo(pedido="p1")
        self.pedir("tirar")
        with self.assertRaisesRegex(revisar.Recusa, "pedido é antigo"):
            self.marcar_robo(pedido="p1")
        self.marcar_robo(pedido="p2")
        self.marcar_robo("13:00", pedido="p3")
        with self.assertRaisesRegex(revisar.Recusa, "pedido é antigo"):
            self.marcar_robo(pedido="p2")
        self.marcar_robo("13:00", pedido="p3")
        self.assertEqual(marcas_do_robo.ler(self.pasta)["a"]["hora"], "13:00")
        self.pedir("tirar", anula="p4")
        with self.assertRaisesRegex(revisar.Recusa, "pedido é antigo"):
            self.marcar_robo(pedido="p4")
        self.assertEqual(marcas_do_robo.ler(self.pasta), {})

    def test_cancelar_o_que_ja_saiu_e_recusado(self):
        self.tocar()
        self.rodar()
        self.recusa("não deu para cancelar", "tirar")

    def test_nota_depois_do_sim_aparece_na_tela_e_segura_na_hora(self):
        self.marcar_robo()
        self.assertEqual(self.dados()["agenda"]["segura"], "")
        anotar_na_barra(self.pasta, "muda o fim")
        self.assertIn("você anotou", self.dados()["agenda"]["segura"])
        depois = datetime.fromisoformat(marcas_do_robo.ler(self.pasta)["a"]["quando"]) + timedelta(seconds=1)
        with mock.patch.object(robo_pc, "_agora", lambda: depois):
            robo_pc.vigiar(self.pasta)
            robo = self.rodar()
        self.assertEqual((robo["estado"], self.chamadas()), ("nao_saiu", []))
        self.assertIn("você anotou", robo["frase"])

    def test_nota_na_espera_do_postar_agora_tambem_segura(self):
        self.tocar()
        anotar_na_barra(self.pasta, "espera")
        self.assertEqual((self.rodar()["estado"], self.chamadas()), ("nao_saiu", []))

    def test_saida_anotada_do_robo_segura_a_api_por_30_minutos(self):
        self.outro_post("um texto diferente")
        amanha = marcar.agora_no_fuso(self.pasta) + timedelta(days=1)
        self.pedir("agendar", id="b", caminho="api", dia=f"{amanha:%Y-%m-%d}", hora="12:00")
        marcado = fila.momento(fila.ler(self.pasta)["posts"][0]["quando"])
        saiu.anotar_na_mao(self.pasta, (marcado - timedelta(minutes=11)).isoformat(), "outro texto do robô", None)
        def prontos(**depois):
            return len(publicar.Rodada(fila.ler(self.pasta), self.pasta, marcado + timedelta(**depois), self.caminhos()).prontos())
        self.assertEqual((prontos(minutes=1), prontos(minutes=20)), (0, 1))


class RoboPeloApp(ComRobo):
    def test_marcar_guarda_o_sim_e_nada_dispara_nem_entra_na_fila(self):
        self.assertEqual(self.marcar_robo()["aviso"], robo_pc.RESERVADO)
        post = self.dados()
        ficha = post["agenda"]
        self.assertEqual((ficha["estado"], ficha["hora"], ficha["sai_sozinho"], post["caminho"]), ("marcado", "12:00", True, "site"))
        self.assertEqual((self.lancados, self.chamadas(), self.enviados(), fila.ler(self.pasta)["posts"]), ([], [], [], []))

    def test_tirar_da_agenda_apaga_o_horario(self):
        self.marcar_robo()
        self.pedir("tirar")
        self.assertEqual((self.dados()["agenda"], marcas_do_robo.ler(self.pasta)), (None, {}))

    def test_mexer_no_texto_derruba_o_sim(self):
        self.marcar_robo()
        self.versao(texto="outro texto")
        post = self.dados()
        self.assertEqual((post["agenda"], post["robo"]["estado"]), (None, "nao_saiu"))
        self.assertIn("mudou", post["robo"]["frase"])

    def test_tela_velha_nao_marca(self):
        selo = self.dados()["selo"]
        self.versao(texto="outro texto")
        self.recusa("mudou", "agendar", caminho="site", dia="2099-01-01", hora="12:00", selo=selo)
        self.assertEqual(marcas_do_robo.ler(self.pasta), {})

    def test_horario_passado_nao_marca(self):
        self.recusa("já passou", "agendar", caminho="site", dia="2020-01-01", hora="12:00")

    def test_hora_que_chega_sem_disparo_aparece_como_nao_saiu(self):
        self.marcar_robo()
        depois = robo_pc._agora() + timedelta(days=3)
        with mock.patch.object(robo_pc, "_agora", lambda: depois):
            self.assertIn("não disparou", robo_pc.ver(self.pasta, "a")["motivo"])

    def test_trinta_minutos_valem_entre_o_robo_e_a_api(self):
        self.outro_post("um texto diferente")
        self.marcar_robo()
        dia = f"{marcar.agora_no_fuso(self.pasta) + timedelta(days=1):%Y-%m-%d}"
        for caminho in ("api", "site"):
            with self.assertRaisesRegex(revisar.Recusa, "30 minutos"):
                self.pedir("agendar", id="b", caminho=caminho, dia=dia, hora="12:10")
        self.pedir("agendar", id="b", caminho="api", dia=dia, hora="13:00")
        self.recusa("30 minutos", "agendar", caminho="site", dia=dia, hora="13:10")

    def test_marcar_por_outro_caminho_tira_o_do_robo(self):
        self.marcar_robo()
        dia = f"{marcar.agora_no_fuso(self.pasta) + timedelta(days=1):%Y-%m-%d}"
        self.pedir("agendar", caminho="api", dia=dia, hora="15:00")
        self.assertEqual((marcas_do_robo.ler(self.pasta), self.dados()["agenda"]["hora"]), ({}, "15:00"))

    def test_marcado_para_o_robo_nao_abre_a_mao(self):
        self.marcar_robo()
        self.recusa("Tire da agenda", "mao")

    def test_postar_agora_troca_o_horario_guardado(self):
        self.marcar_robo()
        self.tocar()
        self.assertEqual((self.rodar()["estado"], len(self.chamadas())), ("saiu", 1))

    def test_post_ja_aprovado_vai_ao_pc_e_nada_entra_na_fila_nem_na_api(self):
        self.assertEqual(self.tocar()["aviso"], robo_pc.LARGUE)
        self.assertEqual((self.dados()["robo"]["andando"], self.chamadas()), (True, []))
        robo = self.rodar()
        self.assertEqual((robo["estado"], robo["links"], self.chamadas()), ("saiu", PARTES, ["a selo-do-robo"]))
        self.assertEqual((self.dados()["saida"]["links"], self.enviados(), fila.ler(self.pasta)["posts"]), (PARTES, [], []))

    def test_dois_toques_chamam_uma_vez(self):
        self.tocar()
        self.tocar()
        self.rodar()
        self.rodar()
        self.assertEqual((self.lancados, len(self.chamadas())), (["a"], 1))
        self.recusa("já", "agora", caminho="site")

    def test_clique_sem_confirmacao_e_duvida_e_nao_repete(self):
        self.responde("CLIQUE\nDUVIDA: não vi o post no perfil")
        self.tocar()
        self.assertEqual(self.rodar()["estado"], "duvida")
        self.recusa("dúvida", "agora", caminho="site")
        self.recusa("o robô está com este post", "mao")
        self.assertEqual(len(self.chamadas()), 1)

    def test_demora_demais_e_duvida(self):
        self.tocar()
        with mock.patch.object(robo_pc, "LIMITE_DA_CHAMADA", 0.001):
            self.assertEqual(self.rodar()["estado"], "duvida")

    def test_robo_morto_no_meio_e_duvida_e_antes_de_chegar_ao_pc_nao_saiu(self):
        self.tocar()
        with mock.patch.object(robo_pc, "NASCENDO", timedelta(0)):
            self.assertEqual(self.dados()["robo"]["estado"], "nao_saiu")
            robo_pc._anotar(self.pasta, "a", fase="chamando", chamada=robo_pc._agora().isoformat())
            self.assertEqual(self.dados()["robo"]["estado"], "duvida")
            self.recusa("dúvida", "agora", caminho="site")

    def test_o_dono_usando_o_pc_faz_esperar_e_tentar_de_novo(self):
        self.responde(USANDO, SAIU)
        self.tocar()
        self.assertEqual((self.rodar()["estado"], len(self.chamadas())), ("saiu", 2))

    def test_pc_que_nunca_fica_parado_nao_sai_e_pode_tocar_de_novo(self):
        self.responde(USANDO)
        self.tocar()
        self.assertIn("não ficou parado", self.rodar(prazo=timedelta(0))["frase"])
        self.tocar()
        self.assertEqual(self.lancados, ["a", "a"])

    def test_post_mudado_na_espera_ou_parar_tudo_nao_chega_ao_pc(self):
        for mudar, motivo in ((lambda: self.versao(texto="other words"), "mudou"), (lambda: (self.pasta / "PARAR").touch(), "parar")):
            self.tocar()
            mudar()
            self.assertEqual(robo_pc.rodar(self.pasta, "a", intervalo=0), None)
            self.assertIn(motivo, robo_pc.ver(self.pasta, "a")["motivo"])
        self.assertEqual(self.chamadas(), [])

    def test_pc_fora_de_alcance_nao_chama_o_robo(self):
        (self.robo / "sonda.txt").write_text("o seu PC não responde", encoding="utf-8")
        self.tocar()
        self.assertEqual((self.rodar()["frase"], self.chamadas()), ("Não saiu, porque o seu PC não responde", []))

    def test_selo_de_uma_tela_velha_nao_vai(self):
        self.recusa("mudou", "agora", caminho="site", selo="velho")
        self.assertEqual(self.lancados, [])

    def test_sem_conseguir_ligar_o_robo_recusa(self):
        with mock.patch.object(robo_pc, "lancar", lambda *_: False):
            self.recusa("Nada foi enviado", "agora", caminho="site")
        self.assertEqual(self.dados()["robo"]["estado"], "nao_saiu")


    def test_systemd_que_demora_a_responder_nao_vira_nada_foi_enviado(self):
        def demora(comando, **mais):
            if comando[0] == "systemd-run":
                raise subprocess.TimeoutExpired(comando, 30)
            return RUN(comando, **mais)

        with mock.patch.object(robo_pc, "lancar", LANCAR), mock.patch.object(robo_pc.subprocess, "run", demora):
            self.assertEqual(self.tocar()["aviso"], robo_pc.LARGUE)
        self.assertEqual(self.dados()["robo"]["estado"], "esperando")

    def test_robo_que_nasce_tarde_nao_posta_depois_de_a_tela_dizer_que_nao_saiu(self):
        self.tocar()
        with mock.patch.object(robo_pc, "NASCENDO", timedelta(0)):
            robo_pc.rodar(self.pasta, "a", intervalo=0)
        self.assertEqual((robo_pc.ver(self.pasta, "a")["fase"], self.chamadas()), ("nao_saiu", []))


    def test_parado_site_deixa_o_robo_cinza_e_o_servidor_recusa(self):
        (self.pasta / "PARADO-site").write_text("fechado até conferir", encoding="utf-8")
        robo = next(c for c in app.dados(self.pasta)["caminhos"] if c["id"] == "site")
        self.assertEqual((robo["pronto"], robo["motivo"]), (False, "parado: fechado até conferir"))
        with self.assertRaisesRegex(revisar.Recusa, "parado: fechado"):
            self.tocar()
        self.assertEqual(self.chamadas(), [])


class Relogio(ComRobo):
    def setUp(self):
        super().setUp()
        self.marcar_robo()
        self.quando = datetime.fromisoformat(self.ficha()["quando"])
        self.avisos = []
        remendo = mock.patch.object(robo_pc, "_avisar", lambda _, mensagem: self.avisos.append(mensagem))
        remendo.start()
        self.addCleanup(remendo.stop)

    def ficha(self):
        return marcas_do_robo.ler(self.pasta).get("a")

    def as_horas(self, **depois):
        agora = self.quando + timedelta(**depois)
        return mock.patch.object(robo_pc, "_agora", lambda: agora)

    def bater(self, **depois):
        with self.as_horas(**depois):
            robo_pc.vigiar(self.pasta)

    def sonda(self, texto):
        (self.robo / "sonda.txt").write_text(texto, encoding="utf-8")

    def test_saida_da_api_anotada_segura_o_robo_por_30_minutos(self):
        saiu.anotar_na_mao(self.pasta, (self.quando - timedelta(minutes=10)).isoformat(), "outro texto da api", None)
        with self.as_horas(seconds=1):
            self.assertIn("30 minutos", robo_pc._ainda_nao(self.pasta))
        with self.as_horas(minutes=21):
            self.assertEqual(robo_pc._ainda_nao(self.pasta), "")

    def test_antes_da_hora_nada_sai_e_na_hora_sai_uma_vez(self):
        self.bater(minutes=-1)
        self.assertEqual((self.lancados, self.chamadas()), ([], []))
        self.bater(seconds=1)
        self.bater(seconds=16)
        with self.as_horas(seconds=20):
            robo = self.rodar()
        self.assertEqual((self.lancados, len(self.chamadas()), robo["estado"], robo["links"]), (["a"], 1, "saiu", PARTES))
        self.assertIn("Saiu", self.avisos[-1])

    def test_relogio_reiniciado_dentro_da_tolerancia_dispara(self):
        self.bater(minutes=19)
        self.assertEqual(self.lancados, ["a"])

    def test_relogio_reiniciado_tarde_demais_nao_dispara_e_avisa(self):
        self.bater(minutes=21)
        self.bater(minutes=22)
        self.assertEqual((self.lancados, self.ficha()["fase"], len(self.avisos)), ([], "nao_saiu", 1))
        self.assertIn("AVISE O DONO", self.avisos[0])

    def test_cancelado_nao_dispara(self):
        self.pedir("tirar")
        self.bater(seconds=1)
        self.assertEqual((self.lancados, self.chamadas()), ([], []))

    def test_cancelar_enquanto_espera_o_pc_nao_sai(self):
        self.bater(seconds=1)
        self.sonda("o seu PC está bloqueado")

        def cancela(_):
            self.pedir("tirar")

        with self.as_horas(seconds=20), mock.patch.object(robo_pc.time, "sleep", cancela):
            robo_pc.rodar(self.pasta, "a")
        self.assertEqual((self.ficha(), self.chamadas()), (None, []))

    def test_texto_mudado_nao_sai_e_avisa(self):
        self.versao(texto="outro texto")
        self.bater(seconds=1)
        with self.as_horas(seconds=20):
            self.rodar()
        self.assertEqual((self.ficha()["fase"], self.chamadas()), ("nao_saiu", []))
        self.assertIn("mudou", self.avisos[-1])

    def test_pc_ocupado_espera_e_sai_quando_libera(self):
        self.responde(USANDO, SAIU)
        self.bater(seconds=1)
        with self.as_horas(seconds=20):
            self.assertEqual(self.rodar()["estado"], "saiu")
        self.assertEqual(len(self.chamadas()), 2)

    def test_pc_que_nao_fica_pronto_em_20_minutos_desiste_e_avisa(self):
        self.sonda("o seu PC está bloqueado")
        self.bater(minutes=19, seconds=59)
        with self.as_horas(minutes=20):
            robo = self.rodar()
        self.assertEqual((robo["estado"], self.chamadas()), ("nao_saiu", []))
        self.assertIn("20 minutos (o seu PC está bloqueado)", robo["frase"])
        self.assertIn("AVISE O DONO", self.avisos[-1])

    def test_confere_o_pc_na_reserva_e_avisa_15_minutos_antes(self):
        self.sonda("o seu PC não responde")
        self.bater(hours=-3)
        self.assertEqual((self.dados()["agenda"]["aviso"], self.avisos), ("o seu PC não responde", []))
        self.bater(minutes=-14)
        self.bater(minutes=-13)
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("não está pronto", self.avisos[0])


class Respostas(unittest.TestCase):
    def test_so_e_nao_saiu_quando_o_robo_diz_que_nao_clicou_ou_recusa(self):
        casos = {
            SAIU: "saiu",
            USANDO: "esperar",
            f"PAREI: ele mexeu no PC\n{NADA_FEITO}": "nao_saiu",
            f"CLIQUE\n{NADA_FEITO}": "duvida",
            "o selo aprovado nao bate com o texto e as imagens de agora": "nao_saiu",
            "ha PARAR ou PARADO-site": "nao_saiu",
            "ja houve uma tentativa deste texto": "duvida",
            "ATENCAO: confira o perfil": "duvida",
            "DUVIDA: nao sei": "duvida",
            "Traceback (most recent call last):": "duvida",
            "": "duvida",
        }
        self.assertEqual({saida: robo_pc.veredito(saida)[0] for saida in casos}, casos)

    def test_a_sonda_so_libera_com_uma_janela_do_x(self):
        self.assertEqual(sonda_pc.entender("janelas=1\n"), "")
        for saida in ("janelas=0", "janelas=2", "bloqueado", ""):
            self.assertTrue(sonda_pc.entender(saida), saida)
        self.assertIn("-EncodedCommand", sonda_pc.pedido())


if __name__ == "__main__":
    unittest.main()
