import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from scripts.coletor import guarda, x
from scripts.coletor.x_conta import Recusou

INICIO = datetime(2026, 1, 1, tzinfo=UTC)
CONTA = ("42", {})


def post(numero, quando, texto="olá", conversa=None, **resto):
    return {
        "id": str(numero),
        "conversation_id": str(conversa or numero),
        "created_at": x._hora(quando),
        "text": texto,
        **resto,
    }


def contado(resposta, teto=20):
    pedidos = []

    def chamar(*_):
        pedidos.append(1)
        if len(pedidos) > teto:
            raise AssertionError("não parou de pedir")
        return resposta

    return chamar


class XFalso:
    def __init__(self, posts, mencoes=(), antigo=False):
        self.listas = {"tweets": posts, "mentions": list(mencoes)}
        self.antigo = antigo
        self.agora = INICIO
        self.pedidos = []

    def __call__(self, url, _dados, _cabecalhos):
        partes = urlsplit(url)
        consulta = {nome: valores[0] for nome, valores in parse_qs(partes.query).items()}
        if self.antigo and "post.fields" in consulta:
            raise Recusou(400)
        self.pedidos.append(consulta)
        inicio, fim = consulta["start_time"], consulta["end_time"]
        achados = [item for item in self.listas[partes.path.rsplit("/", 1)[-1]] if inicio <= item["created_at"] < fim]
        comeco = int(consulta.get("pagination_token", 0))
        ate = comeco + int(consulta["max_results"])
        itens = [{**item, "public_metrics": self.numeros(item)} for item in achados[comeco:ate]]
        seguinte = {"next_token": str(ate)} if ate < len(achados) else {}
        return {"meta": {"result_count": len(itens), **seguinte}, **({"data": itens} if itens else {})}

    def numeros(self, item):
        horas = int((self.agora - guarda.momento(item["created_at"])).total_seconds() // 3600)
        repost = "retweet_count" if self.antigo else "repost_count"
        return {"impression_count": horas, "like_count": 1, "reply_count": 0, repost: 2}


class ColetarX(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)

    def rodar(self, falso, agora):
        falso.agora = agora
        return x.coletar(self.pasta, x.Leitor(CONTA, falso), date(2026, 1, 1), agora)

    def medidas(self):
        return {item["id"]: item["metricas"]["visualizacoes"] for item in guarda.ler(self.pasta / "bruto/x-medicoes.jsonl")}

    def test_cada_post_entra_uma_vez_e_e_medido_nas_quatro_idades_mesmo_com_dias_pulados(self):
        posts = [post(numero, INICIO + timedelta(hours=5 * numero)) for numero in range(1, 200)]
        falso = XFalso(posts)
        for dia in (1, 2, 3, 7, 8, 20, 45, 80):
            self.rodar(falso, INICIO + timedelta(days=dia, minutes=dia))
        guardados = [item["id"] for item in guarda.ler(self.pasta / "bruto/x.jsonl")]
        self.assertEqual(sorted(guardados), sorted(f"x:{item['id']}" for item in posts))
        medidas = self.medidas()
        for item in posts:
            for marca, horas in (("24h", 24), ("7d", 168), ("30d", 720)):
                if guarda.momento(item["created_at"]) >= INICIO + timedelta(days=1, minutes=1):
                    self.assertGreaterEqual(medidas[f"x:{item['id']}:{marca}"], horas)

    def test_primeira_vez_pagina_ate_o_fim_e_le_cada_post_uma_vez(self):
        falso = XFalso([post(numero, INICIO + timedelta(minutes=numero)) for numero in range(1, 251)])
        self.assertEqual(self.rodar(falso, INICIO + timedelta(days=60)), (250, 0))
        self.assertEqual(len(falso.pedidos), 4)
        self.assertTrue(all(marca.endswith(":historico") for marca in self.medidas()))

    def test_teto_de_leituras_para_e_nao_gasta_de_novo(self):
        falso = XFalso([post(numero, INICIO + timedelta(minutes=numero)) for numero in range(1, x.TETO_DE_LEITURAS + 200)])
        with self.assertRaises(x.GastoAlto):
            self.rodar(falso, INICIO + timedelta(days=5))
        feitos = len(falso.pedidos)
        with self.assertRaises(x.GastoAlto):
            self.rodar(falso, INICIO + timedelta(days=6))
        self.assertEqual((feitos, len(falso.pedidos)), (x.TETO_DE_LEITURAS // x.POR_PAGINA, feitos))

    def test_aceita_os_nomes_antigos_da_api(self):
        self.rodar(XFalso([post(1, INICIO)], antigo=True), INICIO + timedelta(days=1))
        self.assertEqual(guarda.ler(self.pasta / "bruto/x-medicoes.jsonl")[0]["metricas"]["reposts"], 2)

    def test_sem_numeros_para_em_vez_de_guardar_vazio(self):
        with self.assertRaises(ValueError):
            x.medicao(post(1, INICIO), "24h", INICIO)

    def test_post_estragado_nao_derruba_os_outros(self):
        sem_conversa, sem_texto = post(2, INICIO), post(3, INICIO)
        ontem = {**post(4, INICIO), "created_at": "2026-01-01T99"}
        del sem_texto["text"], sem_conversa["conversation_id"]
        falso = XFalso([post(1, INICIO), sem_conversa, sem_texto, ontem])
        numeros = falso.numeros(post(1, INICIO))
        with mock.patch.object(falso, "numeros", lambda _: numeros):
            self.assertEqual(self.rodar(falso, INICIO + timedelta(days=2)), (1, 3))
        self.assertEqual([item["id"] for item in guarda.ler(self.pasta / "bruto/x.jsonl")], ["x:1"])

    def test_formato_novo_do_x_para_sem_dar_o_dia_por_lido(self):
        falso = XFalso([post(1, INICIO)])
        with mock.patch.object(falso, "numeros", lambda _: {"nome_novo": 1}):
            with self.assertRaisesRegex(RuntimeError, "nada legível"):
                self.rodar(falso, INICIO + timedelta(days=1))
        self.assertEqual(self.rodar(falso, INICIO + timedelta(days=1, hours=1)), (1, 0))

    def test_resposta_incompleta_ou_em_laco_para_sem_dar_o_dia_por_lido(self):
        inteira = {"data": [post(1, INICIO)], "meta": {"result_count": 1}}
        casos = {
            "sem dados": {"errors": [{"title": "Service Unavailable"}]},
            "faltam itens": {**inteira, "meta": {"result_count": 5}},
            "mesma página": {"meta": {"result_count": 0, "next_token": "a"}},
        }
        for nome, resposta in casos.items():
            with self.subTest(nome), self.assertRaisesRegex(RuntimeError, "incompleta"):
                x.coletar(self.pasta, x.Leitor(CONTA, contado(resposta)), date(2026, 1, 1), INICIO + timedelta(days=1))
            self.assertFalse((self.pasta / "bruto/x-estado.json").exists())

    def test_segredo_num_post_nao_chega_ao_disco(self):
        self.rodar(XFalso([post(1, INICIO, "MEU_TOKEN=" + "abc12345xyz")]), INICIO + timedelta(days=1))
        self.assertEqual(guarda.ler(self.pasta / "bruto/x.jsonl")[0]["texto"], "MEU_TOKEN=[segredo]")

    def test_mencao_e_guardada_sem_autor_e_so_uma_vez(self):
        falso = XFalso([], [post(7, INICIO, "@dona concordo", 3, author_id="99")])
        self.rodar(falso, INICIO + timedelta(days=1))
        self.rodar(falso, INICIO + timedelta(days=2))
        [mencao] = guarda.ler(self.pasta / "bruto/x.jsonl")
        self.assertEqual(mencao["tipo"], "mencao")
        self.assertNotIn("99", str(mencao))

    def test_formatos(self):
        citado = {"urls": [{"expanded_url": "https://x.com/alguem/status/9"}]}
        casos = {
            "post": post(1, INICIO),
            "citacao": post(1, INICIO, entities=citado),
            "resposta": post(2, INICIO, "@alguem sim", 1),
            "fio": post(2, INICIO, "continua", 1),
        }
        for tipo, item in casos.items():
            self.assertEqual(x.registro(item)["tipo"], tipo)

    def test_post_longo_vem_inteiro(self):
        item = post(1, INICIO, "curto…", note_post={"text": "texto &amp; inteiro"})
        self.assertEqual(x.registro(item)["texto"], "texto & inteiro")

    def test_catalogo_usa_a_medicao_mais_nova(self):
        falso = XFalso([post(1, INICIO + timedelta(days=1, hours=2))])
        for dia in (1, 2, 3, 9):
            self.rodar(falso, INICIO + timedelta(days=dia, hours=1))
        bruto = self.pasta / "bruto"
        [ficha] = x.catalogo(guarda.ler(bruto / "x.jsonl"), guarda.ler(bruto / "x-medicoes.jsonl"))
        self.assertEqual(set(ficha["por_idade"]), {"chegada", "24h", "7d"})
        self.assertEqual(ficha["metricas"], ficha["por_idade"]["7d"])
