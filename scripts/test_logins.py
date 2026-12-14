import contextlib
import importlib.util
import io
import json
import os
import subprocess
import time
import types
import unittest
from unittest import mock

from scripts.test_crew import CrewCase

PC_COM_SESSOES = dict(arquivo=True, dominios={
    "dash.cloudflare.com": dict(n=3, vivos=3, criado="2026-12-10", expira="2027-01-01"),
    "ankiweb.net": dict(n=2, vivos=0, criado="2026-01-02", expira=None),
})
SEGREDOS = {("PerpetualMiner", "publicacao"): ["ANKIWEB_USUARIO", "CLOUDFLARE_ACCOUNT_ID"], ("Nova-AI", "release"): ["CHAVE_PRIVADA_DE_ATUALIZACAO"]}


class LoginsCase(CrewCase):
    def setUp(self):
        super().setUp()
        self.logins = self.crew.module("logins")
        self.segredos, self.pc = dict(SEGREDOS), dict(PC_COM_SESSOES)
        self.consultas = []
        self.disparos = []
        self.crew.module("crew_atraso").linhas = lambda: []
        self.logins.disparar = lambda: self.disparos.append(1)
        self.logins.nomes_dos_segredos = self.nomes_dos_segredos
        self.logins.cookies_do_pc = self.cookies_do_pc

    def cru(self):
        spec = importlib.util.spec_from_file_location("logins_cru", os.path.join(os.path.dirname(__file__), "logins.py"))
        modulo = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(modulo)
        modulo.Fail, modulo.crew = self.crew.Fail, self.logins.crew
        return modulo

    def nomes_dos_segredos(self, repo, environment):
        self.consultas.append(("gh", repo, environment))
        achado = self.segredos[(repo, environment)]
        if isinstance(achado, Exception):
            raise achado
        return achado

    def cookies_do_pc(self, host, arquivo, dominios):
        self.consultas.append(("ssh", host, arquivo, tuple(dominios)))
        if isinstance(self.pc, Exception):
            raise self.pc
        return self.pc

    def estados(self, forcar=True):
        return {chave: r["estado"] for chave, r in self.logins.estado(forcar)["itens"].items()}

    def envelhecer(self, segundos):
        cache = self.logins.ler_cache()
        cache["em"] = (self.logins.datetime.datetime.now().astimezone() - self.logins.datetime.timedelta(seconds=segundos)).isoformat(timespec="seconds")
        self.logins.gravar_cache(cache)


class Estado(LoginsCase):
    def test_cada_item_sai_ok_ou_falta_pelo_estado_lido(self):
        self.assertEqual(self.estados(), {
            "segredo:PerpetualMiner/publicacao/ANKIWEB_USUARIO": "ok",
            "segredo:PerpetualMiner/publicacao/ANKIWEB_SENHA": "falta",
            "segredo:PerpetualMiner/publicacao/CLOUDFLARE_API_TOKEN": "falta",
            "segredo:PerpetualMiner/publicacao/CLOUDFLARE_ACCOUNT_ID": "ok",
            "segredo:Nova-AI/release/CHAVE_PRIVADA_DE_ATUALIZACAO": "ok",
            "sessao:dash.cloudflare.com": "ok",
            "sessao:ankiweb.net": "falta",
            "sessao:github.com": "falta",
        })

    def test_cookie_vencido_ou_ausente_e_falta_e_o_vivo_traz_a_data(self):
        itens = self.logins.estado(True)["itens"]
        self.assertEqual(itens["sessao:ankiweb.net"]["detalhe"], "só cookies vencidos")
        self.assertEqual(itens["sessao:github.com"]["detalhe"], "sem cookie desse domínio")
        self.assertEqual(itens["sessao:dash.cloudflare.com"]["criado"], "2026-12-10")

    def test_o_perfil_que_nao_existe_e_falta(self):
        self.pc = dict(arquivo=False)
        self.assertEqual({v for k, v in self.estados().items() if k.startswith("sessao")}, {"falta"})

    def test_pergunta_uma_vez_por_environment_e_uma_vez_ao_pc(self):
        self.estados()
        self.assertEqual(sorted(c for c in self.consultas if c[0] == "gh"), [("gh", "Nova-AI", "release"), ("gh", "PerpetualMiner", "publicacao")])
        ssh = [c for c in self.consultas if c[0] == "ssh"]
        arquivo = self.crew.load("config/logins.json")["perfil"]["cookies"]
        self.assertEqual(ssh, [("ssh", "windows-pc", arquivo, ("dash.cloudflare.com", "ankiweb.net", "github.com"))])

    def test_ssh_fora_do_ar_e_nao_conferido_nunca_falta(self):
        self.pc = self.logins.Indisponivel("ssh windows-pc: cannot reach")
        estados = self.estados()
        self.assertEqual({v for k, v in estados.items() if k.startswith("sessao")}, {"não conferido"})
        self.assertEqual(estados["segredo:Nova-AI/release/CHAVE_PRIVADA_DE_ATUALIZACAO"], "ok")

    def test_gh_fora_do_ar_e_nao_conferido_so_naquele_environment(self):
        self.segredos[("PerpetualMiner", "publicacao")] = self.logins.Indisponivel("gh: sem rede")
        estados = self.estados()
        self.assertEqual({v for k, v in estados.items() if "PerpetualMiner" in k}, {"não conferido"})
        self.assertEqual(estados["segredo:Nova-AI/release/CHAVE_PRIVADA_DE_ATUALIZACAO"], "ok")

    def test_o_script_do_pc_nao_pede_valor_de_cookie(self):
        self.assertNotIn("value", self.logins.SCRIPT_DO_PC)
        self.assertIn("select host_key, creation_utc, expires_utc, has_expires from cookies", self.logins.SCRIPT_DO_PC)

    def test_o_cache_guarda_so_nomes_e_datas(self):
        self.estados()
        with open(os.path.join(self.state, "_logins.json"), encoding="utf-8") as f:
            self.assertEqual(set(json.load(f)), {"em", "itens"})


class Cache(LoginsCase):
    def test_dentro_de_uma_hora_nao_pergunta_de_novo(self):
        self.estados()
        antes = len(self.consultas)
        self.envelhecer(3000)
        self.logins.estado()
        self.assertEqual(len(self.consultas), antes)

    def test_depois_de_uma_hora_confere_de_novo(self):
        self.estados()
        antes = len(self.consultas)
        self.envelhecer(3700)
        self.logins.estado()
        self.assertEqual(len(self.consultas), 2 * antes)

    def test_cache_com_nao_conferido_so_vale_cinco_minutos(self):
        self.pc = self.logins.Indisponivel("fora")
        self.estados()
        antes = len(self.consultas)
        self.envelhecer(120)
        self.logins.estado()
        self.assertEqual(len(self.consultas), antes)
        self.envelhecer(400)
        self.pc = PC_COM_SESSOES
        self.logins.estado()
        self.assertGreater(len(self.consultas), antes)

    def test_item_novo_na_config_invalida_o_cache(self):
        self.estados()
        cache = self.logins.ler_cache()
        del cache["itens"]["sessao:github.com"]
        self.logins.gravar_cache(cache)
        self.assertFalse(self.logins.valido(self.logins.ler_cache()))

    def test_cache_ilegivel_e_ignorado(self):
        os.makedirs(self.state)
        with open(os.path.join(self.state, "_logins.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self.estados(forcar=False)["sessao:github.com"], "falta")


class NoBoard(LoginsCase):
    def board_text(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False))
        return saida.getvalue()

    def linha(self):
        return next(x for x in self.board_text().splitlines() if x.startswith("Logins:"))

    def test_a_linha_logins_resume_ok_falta_e_nao_conferido(self):
        self.pc = self.logins.Indisponivel("fora")
        self.logins.estado(True)
        linha = self.linha()
        self.assertIn("ok: ANKIWEB_USUARIO, CLOUDFLARE_ACCOUNT_ID, CHAVE_PRIVADA_DE_ATUALIZACAO", linha)
        self.assertIn("falta: ANKIWEB_SENHA, CLOUDFLARE_API_TOKEN", linha)
        self.assertIn("não conferido: sessão dash.cloudflare.com, sessão ankiweb.net, sessão github.com", linha)

    def test_o_board_nunca_espera_a_conferencia_e_serve_o_ultimo_valor(self):
        self.logins.estado(True)
        self.envelhecer(4000)
        consultas = len(self.consultas)
        self.assertIn("ok: ANKIWEB_USUARIO", self.linha())
        self.assertEqual(len(self.consultas), consultas)
        self.assertEqual(len(self.disparos), 1)

    def test_cache_em_dia_nao_dispara_atualizacao(self):
        self.logins.estado(True)
        self.linha()
        self.assertEqual(self.disparos, [])

    def test_sem_cache_o_board_diz_que_ainda_nao_conferiu_e_dispara(self):
        self.assertEqual(self.linha(), "Logins: ainda não conferido (conferindo em segundo plano)")
        self.assertEqual(len(self.disparos), 1)
        self.assertEqual(self.consultas, [])

    def test_so_uma_atualizacao_por_vez(self):
        self.linha()
        self.linha()
        self.assertEqual(len(self.disparos), 1)

    def test_trava_esquecida_vence_em_dez_minutos(self):
        self.linha()
        trava = self.logins.arquivo_da_trava()
        velho = time.time() - 599
        os.utime(trava, (velho, velho))
        self.linha()
        self.assertEqual(len(self.disparos), 1)
        velho = time.time() - 601
        os.utime(trava, (velho, velho))
        self.linha()
        self.assertEqual(len(self.disparos), 2)

    def test_falha_ao_abrir_o_processo_solta_a_trava(self):
        def falha():
            raise OSError("sem fork")

        self.logins.disparar = falha
        self.assertFalse(self.logins.atualizar_em_segundo_plano())
        self.assertFalse(os.path.exists(self.logins.arquivo_da_trava()))

    def test_o_processo_de_fundo_roda_logins_atualizar_sem_prender_o_terminal(self):
        with mock.patch.object(subprocess, "Popen") as popen:
            self.cru().disparar()
        argv = popen.call_args.args[0]
        self.assertEqual((os.path.basename(argv[1]), argv[2:]), ("logins.py", ["atualizar"]))
        self.assertEqual(popen.call_args.kwargs["stdin"], subprocess.DEVNULL)

    def test_atualizar_confere_o_vencido_e_solta_a_trava(self):
        self.logins.atualizar_em_segundo_plano()
        self.logins.carregar = lambda: self.crew
        self.crew.module("crew_atraso").refresh = lambda: self.consultas.append(("atraso",))
        self.assertEqual(self.logins.atualizar(), 0)
        self.assertIn(("atraso",), self.consultas)
        self.assertEqual(self.estados(forcar=False)["sessao:github.com"], "falta")
        self.assertFalse(os.path.exists(self.logins.arquivo_da_trava()))

    def test_falha_inesperada_nao_derruba_o_board(self):
        self.logins.ler_cache = lambda: (_ for _ in ()).throw(OSError("disco"))
        self.assertIn("Logins: não conferido (disco)", self.board_text())


if __name__ == "__main__":
    unittest.main()
