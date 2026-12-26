import json
import os
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest import mock

from scripts.coletor import saude_pagina, seu_dia_pagina

AGORA = datetime(2026, 3, 10, 18, 0, tzinfo=UTC)
CHEIO = {
    "dia": "2026-03-10",
    "atualizado": "2026-03-10T14:00:00-03:00",
    "resumo": {
        "decidiu": [{"pergunta": "Ligar <b>?", "resposta": "Sim"}],
        "andou": [],
        "aberto": [{"texto": "Posso ligar?"}],
        "fora": 2,
    },
    "projetos": [
        {
            "nome": "bia",
            "mudancas": [
                {
                    "texto": "A fila não trava.",
                    "url": "https://github.com/bia/bia/pull/1",
                },
                {"texto": "Ruim", "url": "javascript:x"},
            ],
        }
    ],
    "rodape": [
        {"nome": "WhatsApp", "veio": 4, "de": 32, "nota": "28 ainda não entraram hoje"}
    ],
    "ideias": [
        {
            "id": "i1",
            "en": "Ship it.",
            "pt": "Entregue.",
            "de": "bora entregar",
            "estado": "nova",
        },
        {"id": "i2", "en": "Gone", "pt": "x", "de": "x", "estado": "descartada"},
    ],
    "aprendi": [
        {
            "id": "a1",
            "tipo": "voz",
            "regra": "Frases curtas.",
            "frase": "corta isso",
            "estado": "proposta",
        }
    ],
}


class Pagina(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)

    def ver(self, dados=None, saida=0):
        self.rodadas = []

        def rodar(comando, **resto):
            self.rodadas.append(comando)
            return subprocess.CompletedProcess(comando, saida, stdout="", stderr="")

        if dados:
            (self.pasta / f"{dados['dia']}.json").write_text(json.dumps(dados))
        codigo, _, corpo = seu_dia_pagina.responder(self.pasta, AGORA, rodar)
        return codigo, corpo.decode()

    def test_cada_ideia_mostra_a_data_da_fonte_e_a_conversa_do_whatsapp(self):
        base = {"en": "Ship it.", "pt": "Entregue.", "de": "", "estado": "nova", "data": "2026-02-27"}
        casos = ({"id": "i1"}, {"id": "i2", "anotada": True}, {"id": "i3", "de": "bora", "zap": "2026-01-15"})
        _, html = self.ver(CHEIO | {"ideias": [base | caso for caso in casos]})
        for trecho in ("Fonte (27/02)", "Sem fonte datada; ideia anotada (27/02)", "Veio de (27/02): «bora»", "conversa sua no WhatsApp (15/01)"):
            self.assertIn(trecho, html)
        self.assertEqual(html.count("WhatsApp ("), 1)

    def test_mostra_as_cinco_partes_escapadas(self):
        codigo, html = self.ver(CHEIO)
        self.assertEqual(codigo, 200)
        for trecho in (
            "Ligar &lt;b&gt;?",
            "Posso ligar?",
            "A fila não trava.",
            "Ship it.",
            "Frases curtas.",
            "4 de 32",
            "2 itens ficaram de fora",
        ):
            self.assertIn(trecho, html)
        self.assertNotIn("javascript:", html)
        self.assertNotIn("Gone", html)
        self.assertIn('data-acao="guardar" data-id="i1"', html)
        self.assertIn('data-acao="sim" data-id="a1"', html)

    def test_lista_longa_deixa_cinco_a_vista_e_recolhe_o_resto(self):
        muitas = [{"pergunta": f"Pergunta {n}?", "resposta": "Sim"} for n in range(8)]
        _, html = self.ver({**CHEIO, "resumo": {**CHEIO["resumo"], "decidiu": muitas}})
        resto = html.index("<summary>Mais 3</summary>")
        self.assertLess(html.index("Pergunta 4?"), resto)
        self.assertGreater(html.index("Pergunta 5?"), resto)

    def test_atualiza_ao_abrir_e_avisa_se_falhar(self):
        _, html = self.ver(CHEIO)
        self.assertEqual(
            self.rodadas, [["python3", "-B", "-m", "scripts.coletor.seu_dia"]]
        )
        self.assertNotIn("Não consegui atualizar", html)
        self.assertIn("Não consegui atualizar", self.ver(CHEIO, saida=1)[1])
        self.ver({**CHEIO, "atualizado": "2026-03-10T14:59:00-03:00"})
        self.assertEqual(self.rodadas, [])

    def test_resumo_de_ontem_diz_de_que_dia_e(self):
        self.assertIn("Resumo do dia", self.ver(CHEIO)[1])
        html = self.ver({**CHEIO, "referente": "2026-03-09"})[1]
        self.assertIn("Resumo de ontem, segunda 09/03", html)

    def test_ideias_antes_da_montagem_nao_apagam_a_pagina(self):
        self.ver(CHEIO)
        (self.pasta / "2026-03-11.json").write_text(
            '{"dia": "2026-03-11", "ideias": []}'
        )
        self.assertIn("Posso ligar?", self.ver()[1])

    def test_depois_do_sim_nao_pergunta_de_novo(self):
        (self.pasta / "veredito.jsonl").write_text(
            '{"dia": "2026-03-09", "acao": "vir", "texto": ""}\n'
        )
        html = self.ver(CHEIO)[1]
        self.assertNotIn("Pode vir todo dia assim", html)
        self.assertIn("Quero mudar algo", html)

    def test_barra_vem_do_arquivo_privado(self):
        self.assertNotIn("barra.js", self.ver(CHEIO)[1])
        url = "https://casa.exemplo.invalid/barra.js"
        (self.pasta / "barra.txt").write_text(url + "\n", encoding="utf-8")
        self.assertIn(f'<script src="{url}" defer></script>', self.ver(CHEIO)[1])

    def test_traducao_rotulada_e_pergunta_no_fim(self):
        _, html = self.ver(CHEIO)
        for trecho in (
            "Em português",
            "O que você decide",
            "Pode vir todo dia assim",
            "Quero mudar algo",
            "<textarea",
        ):
            self.assertIn(trecho, html)

    def test_ideia_sem_origem_nao_mostra_de_onde_veio(self):
        _, html = self.ver({**CHEIO, "ideias": [{**CHEIO["ideias"][0], "de": ""}]})
        self.assertNotIn("Veio de", html)

    def test_mostra_o_formato_so_quando_tem_o_motivo(self):
        base = CHEIO["ideias"][0]
        self.assertNotIn("Formato:", self.ver(CHEIO | {"ideias": [base]})[1])
        _, html = self.ver(CHEIO | {"ideias": [base | {"formato": "thread", "porque_formato": "a prova <não> cabe"}]})
        self.assertIn("Formato: thread (a prova &lt;não&gt; cabe)", html)

    def test_sem_ideias_nem_aprendizado_avisa(self):
        _, html = self.ver({
            chave: valor
            for chave, valor in CHEIO.items()
            if chave not in ("ideias", "aprendi")
        })
        self.assertEqual(html.count("Ainda não há."), 2)

    def test_sem_arquivo_ou_de_outro_dia_nao_finge_que_esta_em_dia(self):
        self.assertIn("ainda não foi montada", self.ver()[1])
        self.assertIn(
            "A página de hoje não foi montada",
            self.ver({**CHEIO, "dia": "2026-03-08"})[1],
        )

    def test_arquivo_quebrado_avisa(self):
        (self.pasta / "2026-03-10.json").write_text("{")
        self.assertIn("ainda não foi montada", self.ver()[1])


class Acao(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.chamadas = []

    def agir(self, pedido, saida=0, frase="Guardado."):
        def rodar(comando, **resto):
            self.chamadas.append(comando)
            return subprocess.CompletedProcess(comando, saida, stdout=frase, stderr="")

        codigo, _, corpo = seu_dia_pagina.agir(pedido, rodar, self.pasta)
        return codigo, json.loads(corpo)["frase"]

    def test_chama_o_comando_da_voz(self):
        self.assertEqual(self.agir({"acao": "guardar", "id": "i1"}), (200, "Guardado."))
        self.assertEqual(
            self.chamadas,
            [["python3", "-m", "scripts.aprender.seu_dia", "guardar", "i1"]],
        )

    def test_toque_repetido_nao_roda_de_novo(self):
        dados = {**CHEIO, "ideias": [{**CHEIO["ideias"][0], "estado": "guardada"}]}
        (self.pasta / "2026-03-10.json").write_text(json.dumps(dados))
        self.assertEqual(
            self.agir({"acao": "guardar", "id": "i1"}), (200, "Já estava feito.")
        )
        self.assertEqual(self.chamadas, [])

    def test_erro_do_comando_volta_com_a_frase(self):
        self.assertEqual(
            self.agir({"acao": "sim", "id": "a1"}, 1, "Não achei."), (409, "Não achei.")
        )

    def test_recusa_acao_e_id_fora_do_formato(self):
        for pedido in (
            {"acao": "publicar", "id": "i1"},
            {"acao": "sim", "id": "-x"},
            {"acao": "sim", "id": "a b"},
            {"acao": "sim"},
        ):
            self.assertEqual(self.agir(pedido)[0], 400)
            self.assertEqual(self.chamadas, [])


class Veredito(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        self.avisos = []

    def agir(self, pedido, saida=0):
        def rodar(comando, **resto):
            self.avisos.append(comando[-1])
            return subprocess.CompletedProcess(comando, saida, stdout="", stderr="")

        codigo, _, corpo = seu_dia_pagina.agir(pedido, rodar, self.pasta)
        return codigo, json.loads(corpo)["frase"]

    def test_guarda_avisa_o_chief_uma_vez(self):
        pedido = {"acao": "mudar", "id": "2026-03-10", "texto": "menos\nlinhas"}
        self.assertEqual(self.agir(pedido)[0], 200)
        self.assertEqual(self.agir(pedido), (200, "Já estava feito."))
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("Quero mudar algo: menos linhas", self.avisos[0])
        self.assertEqual((self.pasta / "veredito.jsonl").stat().st_mode & 0o777, 0o600)

    def test_aviso_que_falha_nao_some(self):
        pedido = {"acao": "vir", "id": "2026-03-10"}
        self.assertEqual(self.agir(pedido, 1)[0], 409)
        self.assertEqual(self.agir(pedido)[0], 200)
        self.assertEqual(len(self.avisos), 2)

    def test_mudar_sem_texto_e_recusado(self):
        self.assertEqual(self.agir({"acao": "mudar", "id": "2026-03-10"})[0], 400)
        self.assertEqual(self.avisos, [])


class Rotas(unittest.TestCase):
    def test_o_painel_entrega_a_pagina_e_os_arquivos_dela(self):
        with (
            tempfile.TemporaryDirectory() as casa,
            mock.patch.dict(os.environ, {"HOME": casa}),
        ):
            for caminho in ("/coletor/dia", "/coletor/dia.js", "/coletor/dia.css"):
                self.assertEqual(saude_pagina.responder(caminho)[0], 200, caminho)
        self.assertEqual(saude_pagina.agir("/coletor/outra", {})[0], 404)
        self.assertEqual(saude_pagina.agir("/coletor/dia/acao", {})[0], 400)


if __name__ == "__main__":
    unittest.main()
