import subprocess
import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import app, fila, revisar, robo_pc, site, sonda_pc
from scripts.posts_x.test_caminhos_e_checks import DoApp

LANCAR, RUN = robo_pc.lancar, subprocess.run
PARTES = [f"https://x.com/fromvinicius/status/{n}" for n in (111, 222)]
SAIU = f"SAIU: 2 de 2 no ar. parte 1: {PARTES[0]}; parte 2: {PARTES[1]}"
USANDO = f"ESPERA: ele mexeu no PC há 3 s\n{robo_pc.NADA_FEITO}"
FALSO = """import sys
from pathlib import Path
aqui = Path(__file__).parent
with open(aqui / "chamadas.txt", "a") as anotado:
    anotado.write(" ".join(sys.argv[1:]) + "\\n")
respostas = (aqui / "resposta.txt").read_text().split("\\n=\\n")
feitas = len((aqui / "chamadas.txt").read_text().splitlines())
print(respostas[min(feitas, len(respostas)) - 1])
"""


class RoboPeloApp(DoApp):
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

    def rodar(self, **mais):
        robo_pc.rodar(self.pasta, "a", intervalo=0, **mais)
        return self.dados()["robo"]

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


class Respostas(unittest.TestCase):
    def test_so_e_nao_saiu_quando_o_robo_diz_que_nao_clicou_ou_recusa(self):
        casos = {
            SAIU: "saiu",
            USANDO: "esperar",
            f"PAREI: ele mexeu no PC\n{robo_pc.NADA_FEITO}": "nao_saiu",
            f"CLIQUE\n{robo_pc.NADA_FEITO}": "duvida",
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
