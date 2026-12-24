import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda, x_leitura
from scripts.coletor.x_conta import Recusou
from scripts.coletor.x_falso import XFalso, post

INICIO = datetime(2026, 1, 1, tzinfo=UTC)
DIA = timedelta(days=1)
CONTA = ("42", {})
FORA_DO_AR = Recusou(503)


def varios(quantos, inicio=INICIO):
    return [post(numero, inicio + timedelta(minutes=numero)) for numero in range(1, quantos + 1)]


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)

    def rodar(self, falso, agora):
        falso.agora = agora
        leitor = x_leitura.Leitor(CONTA, x_leitura.Caderno(self.pasta), agora, falso)
        contas, erros = [0, 0], []
        for tarefa in x_leitura.tarefas(leitor, date(2026, 1, 1)):
            try:
                for novos, ilegiveis in tarefa():
                    contas = [contas[0] + novos, contas[1] + ilegiveis]
            except RuntimeError as erro:
                erros.append(erro)
        return contas, erros

    def bruto(self, nome="x"):
        return guarda.ler(self.pasta / f"bruto/{nome}.jsonl")

    def estado(self):
        return json.loads((self.pasta / "bruto/x-estado.json").read_text(encoding="utf-8"))

    def liberar(self, agora):
        x_leitura.Caderno(self.pasta).liberar(x_leitura.mes_de(agora))


class Janelas(Base):
    def test_cada_post_entra_uma_vez_e_e_medido_em_cada_idade_mesmo_com_dias_pulados(self):
        posts = [post(numero, INICIO + timedelta(hours=5 * numero)) for numero in range(1, 200)]
        falso = XFalso(posts)
        for dia in (1, 2, 3, 7, 8, 20, 45, 80):
            self.assertEqual(self.rodar(falso, INICIO + timedelta(days=dia, minutes=dia))[1], [])
        self.assertEqual(sorted(item["id"] for item in self.bruto()), sorted(f"x:{item['id']}" for item in posts))
        idades = {}
        for medida in self.bruto("x-medicoes"):
            self.assertEqual(medida["idade_h"], medida["metricas"]["visualizacoes"])
            idades.setdefault(medida["post"], []).append(medida["idade_h"])
        for item in posts:
            if guarda.momento(item["created_at"]) >= INICIO + timedelta(days=1, minutes=1):
                self.assertTrue(all(any(idade >= horas for idade in idades[f"x:{item['id']}"]) for horas in (24, 168, 720)))

    def test_coletor_parado_nao_chama_de_24h_um_numero_de_vinte_dias(self):
        falso = XFalso([post(1, INICIO + timedelta(hours=30))])
        self.rodar(falso, INICIO + DIA)
        self.rodar(falso, INICIO + 21 * DIA)
        self.assertEqual([(item["marca"], item["idade_h"]) for item in self.bruto("x-medicoes")], [("474h", 474)])

    def test_post_apagado_no_x_e_anotado_quando_o_periodo_e_relido(self):
        posts = varios(150, INICIO + timedelta(hours=1))
        falso = XFalso(posts)
        self.rodar(falso, INICIO + timedelta(hours=12))
        self.assertEqual(self.bruto("x-apagados"), [])
        falso.listas["tweets"] = [item for item in posts if item["id"] != "7"]
        self.rodar(falso, INICIO + DIA + timedelta(hours=12))
        self.assertEqual([item["id"] for item in self.bruto("x-apagados")], ["x:7"])

    def test_post_removido_a_mao_nao_volta_quando_o_x_e_relido(self):
        falso = XFalso(varios(3, INICIO + timedelta(hours=1)))
        self.rodar(falso, INICIO + timedelta(hours=12))
        self.assertTrue(x_leitura.remover(self.pasta / "bruto", "x:2"))
        self.assertFalse(x_leitura.remover(self.pasta / "bruto", "x:9"))
        x_leitura.expurgar(self.pasta / "bruto")
        self.rodar(falso, INICIO + DIA + timedelta(hours=12))
        self.assertEqual([item["id"] for item in self.bruto()], ["x:3", "x:1"])
        self.assertEqual({item["post"] for item in self.bruto("x-medicoes")}, {"x:1", "x:3"})

    def test_leitura_que_falha_no_meio_nao_marca_nada_como_apagado(self):
        falso = XFalso(varios(150, INICIO + timedelta(hours=1)))
        self.rodar(falso, INICIO + timedelta(hours=12))
        falso.enderecos, falso.quebras = [], {("tweets", 3): FORA_DO_AR}
        self.assertTrue(self.rodar(falso, INICIO + DIA + timedelta(hours=12))[1])
        self.assertEqual(self.bruto("x-apagados"), [])

    def test_primeira_vez_pagina_ate_o_fim_e_le_cada_post_uma_vez(self):
        falso = XFalso(varios(250))
        self.assertEqual(self.rodar(falso, INICIO + 60 * DIA), ([250, 0], []))
        self.assertEqual((len(falso.pedidos), falso.lidos), (4, 250))
        self.assertEqual({item["marca"] for item in self.bruto("x-medicoes")}, {"historico"})
        self.assertEqual(self.estado()["gasto"], {"2026-03": 250})

    def test_le_so_a_conta_do_login_sem_reposts(self):
        falso = XFalso([post(1, INICIO)], [post(2, INICIO)])
        self.rodar(falso, INICIO + DIA)
        self.assertEqual(falso.enderecos, ["/2/users/42/tweets", "/2/users/42/mentions"])
        self.assertEqual(falso.pedidos[0]["exclude"], "retweets")

    def test_aceita_os_nomes_antigos_da_api(self):
        self.rodar(XFalso([post(1, INICIO)], antigo=True), INICIO + DIA)
        self.assertEqual(self.bruto("x-medicoes")[0]["metricas"]["reposts"], 2)

    def test_mencao_entra_uma_vez_e_segredo_nao_chega_ao_disco(self):
        segredo = "MEU_TOKEN=" + "abc12345xyz"
        falso = XFalso([post(1, INICIO, segredo)], [post(7, INICIO, segredo, 3)])
        for dia in (1, 2):
            self.rodar(falso, INICIO + dia * DIA)
        self.assertEqual([(item["tipo"], item["texto"]) for item in self.bruto()], [
            ("post", "MEU_TOKEN=[segredo]"),
            ("mencao", "MEU_TOKEN=[segredo]"),
        ])


class Falha(Base):
    def test_mencoes_fora_do_ar_nao_fazem_pagar_os_posts_de_novo(self):
        falso = XFalso(varios(949), quebras={"mentions": FORA_DO_AR})
        self.assertEqual(self.rodar(falso, INICIO + DIA)[1], [FORA_DO_AR])
        self.assertEqual((len(self.bruto()), falso.lidos), (949, 949))
        falso.listas["tweets"] = []
        for dia in range(2, 11):
            self.rodar(falso, INICIO + dia * DIA)
        self.assertEqual(falso.lidos, 949)
        falso.quebras = {}
        falso.listas["mentions"] = [post(5000 + dia, INICIO + dia * DIA + timedelta(hours=1)) for dia in range(10)]
        self.assertEqual(self.rodar(falso, INICIO + 11 * DIA), ([10, 0], []))

    def test_queda_no_meio_guarda_o_pago_e_segue_de_onde_parou(self):
        falso = XFalso(varios(450), quebras={("tweets", 3): FORA_DO_AR})
        self.assertEqual(self.rodar(falso, INICIO + DIA), ([200, 0], [FORA_DO_AR]))
        self.assertEqual(self.estado()["gasto"], {"2026-01": 200})
        self.assertEqual(self.rodar(falso, INICIO + DIA)[0], [250, 0])
        self.assertEqual((len(self.bruto()), falso.lidos), (450, 451))
        self.assertEqual(self.estado()["falta"], {"historico": [], "mencoes": []})

    def test_o_que_faltou_e_o_que_chegou_depois_entram_juntos(self):
        falso = XFalso(varios(250), quebras={("tweets", 2): FORA_DO_AR})
        self.rodar(falso, INICIO + DIA)
        falso.listas["tweets"] += [post(900, INICIO + timedelta(hours=30))]
        self.assertEqual(self.rodar(falso, INICIO + 2 * DIA)[1], [])
        self.assertEqual(len(self.bruto()), 251)

    def test_ordem_inesperada_nao_faz_pular_posts(self):
        falso = XFalso(varios(250), quebras={("tweets", 2): FORA_DO_AR})
        falso.crescente = True
        self.rodar(falso, INICIO + DIA)
        self.rodar(falso, INICIO + DIA)
        self.assertEqual(len(self.bruto()), 250)

    def test_dois_posts_no_mesmo_segundo_na_emenda(self):
        iguais = [post(numero, INICIO + timedelta(minutes=5)) for numero in range(300, 303)]
        falso = XFalso([*varios(98, INICIO + timedelta(hours=1)), *iguais], quebras={("tweets", 2): FORA_DO_AR})
        self.rodar(falso, INICIO + DIA)
        self.rodar(falso, INICIO + DIA)
        self.assertEqual(len(self.bruto()), 101)

    def test_post_estragado_nao_derruba_os_outros(self):
        sem_conversa, sem_texto = post(2, INICIO), post(3, INICIO)
        ontem = {**post(4, INICIO), "created_at": "2026-01-01T99"}
        del sem_texto["text"], sem_conversa["conversation_id"]
        falso = XFalso([post(1, INICIO), sem_conversa, sem_texto, ontem])
        falso.agora = INICIO
        numeros = falso.numeros(post(1, INICIO))
        with mock.patch.object(falso, "numeros", lambda *_: numeros):
            self.assertEqual(self.rodar(falso, INICIO + 2 * DIA), ([1, 4], []))
        self.assertEqual([item["id"] for item in self.bruto()], ["x:1"])

    def test_formato_novo_do_x_para_sem_dar_o_dia_por_lido(self):
        falso = XFalso([post(1, INICIO)])
        with mock.patch.object(falso, "numeros", lambda *_: {"nome_novo": 1}):
            self.assertRegex(str(self.rodar(falso, INICIO + DIA)[1]), "nada legível")
        self.rodar(falso, INICIO + DIA + timedelta(hours=1))
        self.assertIn("historico", [item["marca"] for item in self.bruto("x-medicoes")])

    def test_resposta_incompleta_ou_em_laco_guarda_o_que_veio_e_le_de_novo(self):
        casos = {
            "sem dados": ({"errors": [{"title": "Service Unavailable"}]}, 0),
            "faltam itens": ({"data": [post(1, INICIO, public_metrics={})], "meta": {"result_count": 5}}, 1),
            "mesma página": ({"meta": {"result_count": 0, "next_token": "a"}}, 0),
        }
        for nome, (resposta, pagos) in casos.items():
            with self.subTest(nome), tempfile.TemporaryDirectory() as outra:
                self.pasta = Path(outra)
                falso = mock.Mock(return_value=resposta)
                self.assertRegex(str(self.rodar(falso, INICIO + DIA)[1]), "incompleta|nada legível")
                self.assertEqual(self.estado()["falta"]["historico"], [["2026-01-01T00:00:00Z", "2026-01-01T23:59:00Z"]])
                self.assertEqual(self.estado()["gasto"].get("2026-01", 0), 2 * pagos)

    def test_paginas_vazias_com_marcador_sempre_novo_param(self):
        pedidos = []

        def chamar(*_):
            pedidos.append(1)
            return {"meta": {"result_count": 0, "next_token": str(len(pedidos))}}

        leitor = x_leitura.Leitor(CONTA, x_leitura.Caderno(self.pasta), INICIO + DIA, chamar)
        with self.assertRaisesRegex(RuntimeError, "páginas demais"):
            list(x_leitura.tarefas(leitor, date(2026, 1, 1))[0]())
        self.assertEqual(len(pedidos), x_leitura.PAGINAS_POR_TRECHO)


class Teto(Base):
    def test_teto_da_rodada_para_guarda_tudo_e_so_segue_quando_liberado(self):
        falso = XFalso([post(1, INICIO)], varios(1499))
        [erro] = self.rodar(falso, INICIO + 5 * DIA)[1]
        self.assertIn("--liberar-x", str(erro))
        self.assertEqual((falso.lidos, len(self.bruto())), (x_leitura.TETO_DA_RODADA, x_leitura.TETO_DA_RODADA))
        self.assertTrue(self.rodar(falso, INICIO + 6 * DIA)[1])
        self.assertEqual(falso.lidos, x_leitura.TETO_DA_RODADA)
        self.liberar(INICIO)
        self.assertEqual(self.rodar(falso, INICIO + 6 * DIA)[1], [])
        self.assertEqual(len(self.bruto()), 1500)
        self.assertLess(falso.lidos, 1510)

    def test_teto_do_mes_segura_volta_no_mes_seguinte_ou_quando_liberado(self):
        x_leitura.Caderno(self.pasta).gastar("2026-01", x_leitura.TETO_DO_MES - 10)
        falso = XFalso(varios(50))
        self.assertIn("mês", str(self.rodar(falso, INICIO + 5 * DIA)[1][0]))
        self.assertEqual((falso.lidos, len(self.bruto())), (10, 10))
        self.rodar(falso, INICIO + 6 * DIA)
        self.assertEqual(falso.lidos, 10)
        self.liberar(INICIO)
        self.assertEqual(self.rodar(falso, INICIO + 6 * DIA)[1], [])
        self.assertEqual(len(self.bruto()), 50)

    def test_no_mes_seguinte_volta_sozinho(self):
        x_leitura.Caderno(self.pasta).gastar("2026-01", x_leitura.TETO_DO_MES)
        falso = XFalso(varios(50))
        self.assertTrue(self.rodar(falso, INICIO + 5 * DIA)[1])
        self.assertEqual(self.rodar(falso, INICIO + 31 * DIA)[1], [])
        self.assertEqual(len(self.bruto()), 50)


class Privados(Base):
    def test_numeros_so_do_dono_so_nas_idades_em_que_o_x_os_mostra(self):
        falso = XFalso([])
        self.rodar(falso, INICIO + DIA)
        self.rodar(falso, INICIO + 2 * DIA)
        privados = ["non_public_metrics" in pedido["post.fields"] for pedido in falso.pedidos]
        self.assertEqual(privados, [False, False, False, True, True, False, False])
