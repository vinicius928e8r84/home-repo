import contextlib
import io
import json
import os
import subprocess
import sys
import types
import unittest

from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import HERE
from scripts.test_crew_mesa import MesaCase

SLUG = "dono/home-repo"
URL = "https://github.com/%s/issues/" % SLUG


def issue(numero, titulo, estado="open", **extra):
    return dict(number=numero, title=titulo, state=estado, labels=[dict(name=r) for r in extra.get("rotulos", ())], body=extra.get("corpo", ""),
                html_url=URL + str(numero), assignees=[dict(login="dono")] if extra.get("pega") else [],
                issue_dependencies_summary=dict(blocked_by=extra.get("bloqueada", 0)))


MAPA = issue(26, "Frota e painel do home-repo", "closed", rotulos=["wayfinder:map"])
SPEC = issue(66, "Spec: o Time cai e volta sozinho", corpo="Saída do mapa [Frota e painel do home-repo](%s26), pelo ticket [A fila](%s34).\n\n## Problem" % (URL, URL))
CITA = issue(84, "Freios dos 4 repos", corpo="Cita o [Frota e painel do home-repo](%s26) de passagem.\nO mapa [Frota](%s26) também." % (URL, URL))
MAPA_ABERTO = issue(506, "Mini rebranding", rotulos=["wayfinder:map"])
MAPA_VELHO = issue(1, "Redesign antigo", "closed", rotulos=["wayfinder:map"])
FRENTE = issue(90, "Freios em todo lugar", rotulos=["frente"])
FILHAS = {
    26: [issue(27, "Como se chama o Time", "closed", rotulos=["wayfinder:grilling"]), issue(28, "Como se chama a Frente", "closed", rotulos=["wayfinder:grilling"])],
    66: [issue(67, "Sinais", "closed"), issue(68, "Conversa", "closed"), issue(78, "Vigia próprio da VPS"), issue(79, "Boot no logon", bloqueada=1)],
    506: [issue(507, "Pesquisa de nomes", "closed", rotulos=["wayfinder:research"]), issue(509, "Pesquisa pega", rotulos=["wayfinder:research"], pega=True),
          issue(510, "Decisão do dono: direção", rotulos=["wayfinder:grilling"])],
    1: [issue(2, "Velho", "closed")],
    90: [issue(91, "Freios no Nova", "closed"), issue(92, "Freios no PerpetualMiner")],
}


class GitHubGravado:
    def __init__(self):
        self.caminhos = []
        self.quebrado = False
        self.issues = [MAPA, SPEC, CITA, MAPA_ABERTO, MAPA_VELHO, FRENTE] + [f for filhas in FILHAS.values() for f in filhas]

    def __call__(self, caminho):
        self.caminhos.append(caminho)
        if self.quebrado:
            raise ValueError("sem rede")
        if "/sub_issues" in caminho:
            return FILHAS.get(int(caminho.split("/")[4]), [])
        if "labels=" in caminho:
            rotulo = caminho.split("labels=")[1].split("&")[0]
            return [i for i in self.issues if rotulo in [r["name"] for r in i["labels"]]]
        return [i for i in self.issues if i["state"] == "open"]


class FrentesCase(MesaCase):
    def setUp(self):
        super().setUp()
        repos = os.path.join(self.tmp, "repos-github.json")
        with open(repos, "w", encoding="utf-8") as f:
            json.dump({"Test": dict(path=self.repo, remote="https://github.com/%s.git" % SLUG, short="t", branch="pi/{task}", default_branch="main")}, f)
        os.environ["CREW_REPOS"] = repos
        self.github = GitHubGravado()
        self.crew.module("crew_frentes").gh_api = self.github

    def texto(self, **campos):
        self.crew.module("crew_frentes").refresh()
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            resultado = self.crew.cmd_mesa(types.SimpleNamespace(**dict(dict(json=False, frente=None), **campos)))
        return resultado if resultado is not None else saida.getvalue()

    def frente(self, texto, numero):
        return texto[texto.index("[Test#%d" % numero):].split("\n- **")[0]

    def na_fila(self, nome, frente):
        os.makedirs(self.state, exist_ok=True)
        tarefa = dict(name=nome, tipo="implement", t=0, desde="2026-12-10T10:00:00+00:00", espera="sem Folga", pedido=dict(repo="Test", frente=frente))
        with open(os.path.join(self.state, "_fila.json"), "w", encoding="utf-8") as f:
            json.dump(dict(tarefas=[tarefa]), f)


class MesaComFrentes(FrentesCase):
    def test_o_mapa_fechado_aparece_pela_spec_que_saiu_dele(self):
        texto = self.texto()
        frota = self.frente(texto, 26)
        self.assertIn("Frota e painel do home-repo", texto)
        self.assertIn("mapa fechado] executando «Spec: o Time cai e volta sozinho» (#66): 2 de 4 feitas", frota)
        self.assertIn("próximo passo: «Vigia próprio da VPS» (#78) · espera: o Chief abrir a próxima Tarefa", frota)

    def test_issue_que_so_cita_o_mapa_nao_vira_a_spec_dele(self):
        self.assertNotIn("Freios dos 4 repos", self.texto())

    def test_mapa_aberto_conta_os_tickets_e_espera_a_rodada_do_dono(self):
        rebranding = self.frente(self.texto(), 506)
        self.assertIn("mapeando: 1 de 3 tickets resolvidos", rebranding)
        self.assertIn("próximo passo: «Decisão do dono: direção» (#510)", rebranding)
        self.assertIn("espera: o Chief abrir a rodada com o Dono", rebranding)

    def test_issue_com_o_rotulo_frente_e_uma_frente_sem_mapa(self):
        freios = self.frente(self.texto(), 90)
        self.assertIn("[Test#90 · frente] andando: 1 de 2 feitas", freios)
        self.assertIn("«Freios no PerpetualMiner» (#92)", freios)

    def test_mapa_fechado_sem_spec_nem_tarefa_sai_da_mesa(self):
        self.assertNotIn("Redesign antigo", self.texto())

    def test_a_tarefa_da_spec_conta_como_da_frente_do_mapa(self):
        self.add_worker(name="t-vps", frente="#66")
        frota = self.frente(self.texto(), 26)
        self.assertIn("espera: os Workers: t-vps", frota)
        self.assertIn("Tarefas: t-vps", frota)

    def test_decisao_da_tarefa_faz_a_frente_esperar_o_dono(self):
        self.add_worker(name="t-vps", frente="Test#26")
        self.decisao("Posso reiniciar a VPS?", worker="t-vps")
        self.assertIn("espera: o Dono: D1; os Workers: t-vps", self.frente(self.texto(), 26))

    def test_tarefa_sem_frente_e_avulsa(self):
        self.add_worker(name="t-solta")
        self.add_worker(name="t-perdida", pane="w4:p2", branch="pi/perdida", frente="#999")
        texto = self.texto()
        avulsas = texto[texto.index("## Avulsas"):texto.index("## Rodando")]
        self.assertIn("## Avulsas (2)", avulsas)
        self.assertIn("t-solta", avulsas)
        self.assertIn("t-perdida (Frente #999 não achada)", avulsas)

    def test_tarefa_na_fila_faz_a_frente_esperar_folga(self):
        self.na_fila("t-fila", "#90")
        self.assertIn("espera: Folga, na Fila: t-fila", self.frente(self.texto(), 90))

    def test_o_json_traz_as_frentes_e_as_avulsas(self):
        self.add_worker(name="t-solta")
        dados = self.texto(json=True)
        self.assertEqual([(f["repo"], f["numero"]) for f in dados["frentes"]], [("Test", 26), ("Test", 90), ("Test", 506)])
        self.assertEqual(dados["avulsas"], ["t-solta"])


class QuadroDeUmaFrente(FrentesCase):
    def test_mostra_so_a_frente_pedida(self):
        self.add_worker(name="t-vps", frente="#66")
        quadro = self.texto(frente="#26")
        self.assertTrue(quadro.startswith("# Quadro: Frota e painel do home-repo"))
        for pedaco in ("- estado: executando «Spec: o Time cai e volta sozinho» (#66): 2 de 4 feitas", "#78 Vigia próprio da VPS: pronta",
                       "#79 Boot no logon: bloqueada", "## Tarefas (1)", "t-vps"):
            self.assertIn(pedaco, quadro)
        for outra in ("Mini rebranding", "Freios em todo lugar", "## Avulsas", "## Cota"):
            self.assertNotIn(outra, quadro)

    def test_a_spec_e_o_repo_tambem_acham_a_frente(self):
        self.assertTrue(self.texto(frente="t#66").startswith("# Quadro: Frota e painel do home-repo"))
        self.assertTrue(self.texto(frente="Test#506").startswith("# Quadro: Mini rebranding"))

    def test_frente_concluida_ainda_tem_quadro(self):
        self.assertIn("- estado: concluída", self.texto(frente="1"))

    def test_numero_que_nao_e_frente_falha_dizendo_o_que_e_frente(self):
        with self.assertRaises(self.crew.Fail) as erro:
            self.texto(frente="#84")
        self.assertIn("rótulo `frente`", erro.exception.error)


class LeituraPeloVigia(FrentesCase):
    def test_a_pagina_da_mesa_mostra_cada_frente(self):
        self.add_worker(name="t-vps", frente="#66")
        self.rodada()
        pagina = self.html()
        frentes = pagina[pagina.index("<h2>Frentes</h2>"):]
        for pedaco in ("Frota e painel do home-repo", "executando «Spec: o Time cai e volta sozinho» (#66): 2 de 4 feitas",
                       "próximo passo: «Vigia próprio da VPS» (#78)", "espera: os Workers: t-vps", "Mini rebranding"):
            self.assertIn(pedaco, frentes)

    def test_le_o_github_uma_vez_a_cada_dez_minutos(self):
        self.rodada()
        lidas = len(self.github.caminhos)
        self.rodada(minutos=3)
        self.assertEqual(len(self.github.caminhos), lidas)
        self.rodada(minutos=10)
        self.assertGreater(len(self.github.caminhos), lidas)

    def test_sem_rede_guarda_a_leitura_anterior_e_diz_o_erro(self):
        self.rodada()
        self.github.quebrado = True
        self.rodada(minutos=11)
        texto = self.texto()
        self.assertIn("Frota e painel do home-repo", texto)
        self.assertIn("sem leitura de Test: sem rede", texto)


class BoardAindaFunciona(unittest.TestCase):
    def test_board_e_apelido_de_mesa(self):
        pasta = pasta_temporaria(self, "crew-board-")
        repos = os.path.join(pasta, "repos.json")
        with open(repos, "w", encoding="utf-8") as f:
            json.dump({"Test": dict(path=pasta, remote="none")}, f)
        ambiente = {k: v for k, v in os.environ.items() if not k.startswith(("CREW_", "TIME_")) and k != "HERDR_PANE_ID"}
        ambiente.update(CREW_STATE_DIR=os.path.join(pasta, "estado"), CREW_REPOS=repos, CREW_LAVISH_HOSTS="", HOME=pasta, USERPROFILE=pasta)
        for comando in ("mesa", "board"):
            saida = subprocess.run([sys.executable, os.path.join(HERE, "crew.py"), comando, "--json"], capture_output=True, text=True,
                                   encoding="utf-8", env=ambiente, timeout=60, check=False)
            self.assertEqual(saida.returncode, 0, saida.stderr)
            self.assertEqual(json.loads(saida.stdout)["frentes"], [])


if __name__ == "__main__":
    unittest.main()
