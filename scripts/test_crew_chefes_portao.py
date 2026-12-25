import json

from scripts.test_crew_chefes import ChefesCase


class SoOSuperior(ChefesCase):
    def setUp(self):
        super().setUp()
        self.ligar()

    def test_pergunta_sem_destino_e_item_para_o_dono_tambem_sao_recusados(self):
        for cmd, campos in (("ask", dict(para=None, repo="PerpetualMiner")), ("dono", dict(acao="add", valor="clicar"))):
            with self.subTest(cmd=cmd), self.assertRaisesRegex(self.crew.Fail, "só o superior fala com o dono"):
                self.rodar(cmd, lambda a: self.fail("chegou ao dono"), eu="chief-pm", **campos)
        self.assertTrue(self.rodar("ask", lambda a: dict(ok=True), para=None, repo="PerpetualMiner")["ok"])
        self.assertTrue(self.rodar("ask", lambda a: dict(ok=True), eu="chief-pm", para=None, em_nome_de="pm-a", repo=None)["ok"])

    def test_so_o_superior_junta_pr_com_o_piloto_ligado_ou_nao(self):
        for ligado in (True, False):
            for eu in self.chefes.FRENTES:
                with self.subTest(eu=eu, ligado=ligado), self.assertRaisesRegex(self.crew.Fail, "só o superior junta PR"):
                    self.rodar("mesclar", lambda a: self.fail("mesclou"), eu=eu, alvo="PerpetualMiner#7")
            self.assertTrue(self.rodar("mesclar", lambda a: dict(ok=True), alvo="PerpetualMiner#7")["ok"])
            self.rodar("chefes", self.chefes.desligar)


class QuemAbreOQue(ChefesCase):
    def setUp(self):
        super().setUp()
        self.ligar()
        self.crew.load = lambda nome, real=self.crew.load: {r: dict(remote="https://github.com/dono/%s.git" % r) for r in ("PerpetualMiner", "home-repo")} if nome == "repos.json" else real(nome)
        prs = [dict(number=n, branch="pi/" + w) for n, w in ((7, "home-f"), (8, "home-x"))]
        self.crew.write_text(self.crew.module("crew_prs").arquivo(), json.dumps(dict(prs={"home-repo": prs})))
        for w in ("home-f", "home-x"):
            self.crew.write_meta(dict(self.crew.read_meta(w), branch="pi/" + w))

    def abre(self, eu, repo, **campos):
        pedido = dict(dict(repo=repo, type="implement", task="novo", request="faça", request_file=None, done="ok", context=None, dry_run=False), **campos)
        return self.rodar("spawn", lambda a: dict(ok=True, name="novo"), eu=eu, **pedido)

    def test_cada_chief_abre_so_no_que_e_dele(self):
        for eu, repo in (("chief-pm", "home-repo"), ("chief-conteudo", "PerpetualMiner"), (None, "PerpetualMiner")):
            with self.subTest(eu=eu, repo=repo), self.assertRaisesRegex(self.crew.Fail, "não abri"):
                self.abre(eu, repo)
        for eu, repo in (("chief-pm", "PerpetualMiner"), ("chief-conteudo", "home-repo"), (None, "home-repo")):
            with self.subTest(eu=eu, repo=repo):
                self.assertTrue(self.abre(eu, repo)["ok"])

    def test_conserto_e_revisao_seguem_o_dono_da_pr(self):
        for eu, pr in (("chief-conteudo", "7"), (None, "8")):
            for campos in (dict(etapa="fix", pr=pr), dict(type="fix", request="conserte a PR #" + pr), dict(type="review", revisa=["home-repo#" + pr])):
                with self.subTest(eu=eu, alvo=pr, campos=campos), self.assertRaisesRegex(self.crew.Fail, "não abri"):
                    self.abre(eu, "home-repo", **campos)
        self.assertTrue(self.abre("chief-conteudo", "home-repo", etapa="fix", pr="8")["ok"])
        self.assertTrue(self.abre(None, "home-repo", etapa="fix", pr="7")["ok"])

    def test_com_a_frente_caida_o_superior_abre_no_lugar_dela(self):
        self.chief("chief-pm", pid=999999999)
        self.assertTrue(self.abre(None, "PerpetualMiner")["ok"])


class DesligadoComPainelAberto(ChefesCase):
    def test_frente_nao_manda_nao_fecha_nao_responde_nao_abre_e_nao_fala_com_o_dono(self):
        self.ligar()
        self.crew.log_decision(dict(id="P1", at=self.crew.now(), worker="pm-a", repo="PerpetualMiner", question="qual?", status="open", para="chief"))
        self.rodar("chefes", self.chefes.desligar)
        nada = lambda a: self.fail("passou")
        for cmd, campos in (("tell", dict(name="pm-a", message="siga")), ("close", dict(name="pm-a", force=True)), ("answer", dict(id="P1", answer="a")),
                            ("ask", dict(para="dono")), ("spawn", dict(repo="PerpetualMiner", dry_run=False))):
            with self.subTest(cmd=cmd), self.assertRaises(self.crew.Fail):
                self.rodar(cmd, nada, eu="chief-pm", **campos)
        self.assertTrue(self.rodar("tell", eu="chief-pm", name="chief", message="gravei o arquivo")["ok"])
