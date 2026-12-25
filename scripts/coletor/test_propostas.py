import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.coletor import guarda, ideias, propostas

DIA = "2026-01-02"
FALA = "eu prefiro escrever o teste antes porque o agente erra menos assim"
PR = "https://github.com/exemplo/projeto/pull/1"


def registro(tipo, texto, **campos):
    return {"id": f"{tipo}:{texto[:12]}", "fonte": "ia", "data": f"{DIA}T12:00:00Z", "tipo": tipo, "texto": texto} | campos


def proposta(**campos):
    return {"assunto": "teste antes do código", "resumo": "por que o teste vem primeiro", "formato_sugerido": "post", "trechos": [1]} | campos


class Propostas(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.pedidos = []
        self.montar(registro("fala", FALA), registro("pr_mesclada", "troca o filtro", link=PR, publico=True))

    def montar(self, *registros):
        linhas = "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in registros)
        guarda.trocar(self.pasta / "filtrado" / f"{DIA}.jsonl", linhas)

    def propor(self, *respostas):
        fila = [item if isinstance(item, str) else json.dumps({"ideias": item}) for item in respostas]

        def perguntar(texto):
            self.pedidos.append(texto)
            return fila.pop(0)

        return propostas.propor(self.pasta, DIA, perguntar)

    def test_ideia_leva_os_campos_do_codigo(self):
        novas, fora = self.propor([proposta(id="x", estado="usada", privacidade="publico", fonte=["y"])])
        guardada = ideias.ler(self.pasta)[0]
        self.assertEqual((novas, dict(fora)), (1, {}))
        self.assertLess(datetime.now(UTC) - guarda.momento(guardada.pop("criada_em")), timedelta(minutes=1))
        self.assertEqual(
            guardada,
            {
                "id": f"{DIA}-geral-1",
                "assunto": "teste antes do código",
                "resumo": "por que o teste vem primeiro",
                "fonte": [registro("fala", FALA)["id"]],
                "formato_sugerido": "post",
                "privacidade": "perguntar",
                "estado": "nova",
            },
        )

    def test_o_que_e_proibido_nao_chega_ao_modelo(self):
        proibidos = ("mencao", "zap", "zap_outro", "colado", "anexo", "repasse", "issue_aberta", "issue_fechada", "resposta", "novo")
        self.montar(
            registro("fala", FALA),
            registro("fala", "isca-marcada", intimo=["saúde"]),
            *(registro(tipo, f"isca-{tipo}") for tipo in proibidos),
        )
        for pasta in ("autoconhecimento", "bruto", "entrada", "dia"):
            for nome in (f"{DIA}.md", f"{DIA}.jsonl"):
                guarda.trocar(self.pasta / pasta / nome, json.dumps(registro("fala", f"isca-{pasta}")) + "\n")
        self.propor([])
        self.assertIn(FALA, self.pedidos[0])
        self.assertNotIn("isca", self.pedidos[0])

    def test_publica_so_quando_tudo_veio_de_pr_publica(self):
        self.montar(
            registro("fala", FALA),
            registro("pr_mesclada", "troca o filtro", link=PR, publico=True),
            registro("pr_mesclada", "muda o painel", link=PR + "2", publico=False),
            registro("pr_mesclada", "o filtro novo tira a senha dita no meio", link=PR + "3", publico=True),
        )
        for trechos, resumo, esperada in (
            ([2], "um filtro novo", "publico"),
            ([1, 2], "um filtro novo", "perguntar"),
            ([3], "um painel novo", "perguntar"),
            ([2], "Escrever o teste ANTES, porque o resto espera", "perguntar"),
            ([2], "escrever o teste antes porque sim", "publico"),
            ([4], "agora o filtro novo tira a senha dita no meio", "publico"),
        ):
            with self.subTest(trechos=trechos, resumo=resumo):
                (self.pasta / "ideias.jsonl").unlink(missing_ok=True)
                self.propor([proposta(trechos=trechos, resumo=resumo)])
                self.assertEqual(ideias.ler(self.pasta)[0]["privacidade"], esperada)

    def test_fonte_da_pr_e_o_link_sem_repetir(self):
        self.propor([proposta(trechos=[2, 2])])
        self.assertEqual(ideias.ler(self.pasta)[0]["fonte"], [PR])

    def test_o_codigo_joga_fora(self):
        guarda.trocar(self.pasta / "terceiros.txt", "Fulana\n")
        for campos, motivo in (
            ({"resumo": "o que a fulana ensinou"}, "pessoa"),
            ({"resumo": "o que [pessoa] ensinou"}, "pessoa"),
            ({"assunto": "fale com ana@exemplo.test"}, "pessoa"),
            ({"resumo": "como paguei minha dívida"}, "assunto íntimo"),
            ({"resumo": "use a senha: " + "jabuti" + "77"}, "segredo"),
            ({"trechos": [3]}, "formato"),
            ({"trechos": [0]}, "formato"),
            ({"trechos": [True]}, "formato"),
            ({"trechos": []}, "formato"),
            ({"trechos": "1"}, "formato"),
            ({"formato_sugerido": "resposta"}, "formato"),
            ({"assunto": " "}, "formato"),
            ({"resumo": 7}, "formato"),
            ({"resumo": "a " * 500}, "formato"),
        ):
            with self.subTest(campos=campos):
                novas, fora = self.propor([proposta(**campos)])
                self.assertEqual((novas, dict(fora)), (0, {motivo: 1}))
        self.assertEqual(dict(self.propor(["solta"])[1]), {"formato": 1})

    def test_assunto_igual_nao_repete(self):
        self.propor([proposta(), proposta(assunto=" Teste antes do CODIGO")])
        self.assertEqual(len(ideias.ler(self.pasta)), 1)
        guardada = ideias.mudar_estado(self.pasta, f"{DIA}-geral-1", "descartada")
        guarda.trocar(self.pasta / "ideias.jsonl", json.dumps(guardada | {"id": "2026-01-01-geral-1"}) + "\n")
        self.assertEqual(dict(self.propor([proposta(assunto="TESTE antes do código")])[1]), {"repetida": 1})
        self.assertIn('"ja_proposto": ["teste antes do código"]', self.pedidos[1])

    def test_dia_que_ja_deu_ideias_nao_chama_o_modelo_de_novo(self):
        self.propor([proposta()])
        antes = ideias.ler(self.pasta)
        self.assertEqual(self.propor([proposta(assunto="outra ideia")]), (0, {"já guardadas deste dia": 1}))
        self.assertEqual((len(self.pedidos), ideias.ler(self.pasta)), (1, antes))

    def test_assunto_antigo_pode_voltar(self):
        velha = (datetime.now(UTC) - timedelta(days=31)).isoformat()
        self.propor([proposta()])
        guardada = ideias.ler(self.pasta)[0] | {"id": "velha", "criada_em": velha}
        guarda.trocar(self.pasta / "ideias.jsonl", json.dumps(guardada) + "\n")
        self.assertEqual(self.propor([proposta()])[0], 1)

    def test_o_que_ja_saiu_vai_no_pedido(self):
        self.montar(registro("fala", FALA), registro("post", "um post do dia"))
        self.propor([])
        self.assertIn('"ja_saiu": ["um post do dia"]', self.pedidos[0])

    def test_no_maximo_cinco(self):
        novas, fora = self.propor([proposta(assunto=f"assunto {vez}") for vez in range(7)])
        self.assertEqual((novas, dict(fora)), (5, {"além do máximo": 2}))

    def test_link_sai_do_texto(self):
        self.propor([proposta(resumo="veja https://exemplo.test/a?b=1 agora")])
        self.assertEqual(ideias.ler(self.pasta)[0]["resumo"], "veja agora")

    def test_dia_sem_material_nao_chama_o_modelo(self):
        self.montar(registro("post", "só um post"))
        self.assertEqual(self.propor(), (0, {}))
        self.assertEqual(self.pedidos, [])

    def test_resposta_torta_tem_uma_segunda_chance(self):
        for torta in ("não sei", '{"ideias": 3}', "[]", '{"ideias": ['):
            with self.subTest(torta=torta), self.assertRaisesRegex(ValueError, "formato pedido"):
                self.propor(torta, torta)
        self.assertEqual(self.propor("não sei", [proposta()])[0], 1)

    def test_resposta_com_texto_em_volta_serve(self):
        self.assertEqual(self.propor("```json\n" + json.dumps({"ideias": [proposta()]}) + "\n```")[0], 1)

    def test_material_grande_e_cortado_e_avisado(self):
        self.montar(*(registro("fala", f"{vez:03}" + "a" * 2000) for vez in range(81)))
        self.assertEqual(dict(self.propor([])[1]), {"trechos que não couberam": 1})
        self.assertIn('"' + "079" + "a" * 1497 + '"', self.pedidos[0])


if __name__ == "__main__":
    unittest.main()
