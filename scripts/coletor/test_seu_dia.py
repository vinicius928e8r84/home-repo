import json
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path

from scripts.coletor import seu_dia

DIA = date(2026, 3, 10)
AGORA = datetime(2026, 3, 10, 18, 0, tzinfo=UTC)


def resposta(pergunta, texto, hora, **mais):
    return {
        "id": pergunta,
        "pergunta": pergunta,
        "resposta": texto,
        "hora": hora,
        "tipo": "resposta",
        **mais,
    }


class Resumo(unittest.TestCase):
    def test_decidiu_so_respostas_do_dia_sem_dinheiro_nem_senha(self):
        itens, fora = seu_dia.decidiu(
            [
                resposta("Ligar o envio?", "Sim", "2026-03-10T09:00:00-03:00"),
                resposta("Posso gastar US$ 2?", "Sim", "2026-03-10T09:01:00-03:00"),
                resposta("Qual a senha da bia?", "nada", "2026-03-10T09:02:00-03:00"),
                resposta("De ontem?", "Sim", "2026-03-09T23:59:00-03:00"),
                resposta("Encerrar", "", "2026-03-10T10:00:00-03:00", tipo="terminei"),
            ],
            DIA,
        )
        self.assertEqual(itens, [{"pergunta": "Ligar o envio?", "resposta": "Sim"}])
        self.assertEqual(fora, 2)

    def test_decidiu_fica_com_a_ultima_resposta_da_mesma_pergunta(self):
        itens, _ = seu_dia.decidiu(
            [
                resposta("Ligar?", "Não", "2026-03-10T09:00:00-03:00", id="a"),
                resposta("Ligar?", "Sim", "2026-03-10T11:00:00-03:00", id="a"),
            ],
            DIA,
        )
        self.assertEqual(itens, [{"pergunta": "Ligar?", "resposta": "Sim"}])

    def test_andou_usa_a_primeira_frase_das_frentes_mexidas_no_dia(self):
        frentes = [
            ["Robô", "O teste passou. Falta ligar.", "", "Nada agora"],
            ["Parada", "Igual.", "", "Nada agora"],
        ]
        mudancas = [
            {"nome": "Robô", "hora": "2026-03-10T08:00:00-03:00"},
            {"nome": "Parada", "hora": "2026-03-08T08:00:00-03:00"},
        ]
        self.assertEqual(
            seu_dia.andou(frentes, mudancas, DIA),
            ([{"frente": "Robô", "texto": "O teste passou."}], 0),
        )

    def test_aberto_traz_perguntas_abertas_e_frentes_que_pedem_algo(self):
        frentes = [
            ["Robô", "x.", "", "Entrar na conta do caio"],
            ["Parada", "x.", "", "Nada agora"],
        ]
        self.assertEqual(
            seu_dia.aberto(["Posso ligar?", "Posso gastar US$ 3?"], frentes),
            (
                [{"texto": "Posso ligar?"}, {"texto": "Robô: Entrar na conta do caio"}],
                1,
            ),
        )


class Projetos(unittest.TestCase):
    def test_agrupa_por_repositorio_e_prefere_a_frase_simples(self):
        prs = [
            {
                "repository": {"name": "bia"},
                "number": 2,
                "title": "fix(x): conserta a fila",
                "url": "https://github.com/bia/bia/pull/2",
            },
            {
                "repository": {"name": "bia"},
                "number": 1,
                "title": "Outro título",
                "url": "https://github.com/bia/bia/pull/1",
            },
        ]
        self.assertEqual(
            seu_dia.projetos(prs, {"bia#1": "A fila não trava mais."}),
            [
                {
                    "nome": "bia",
                    "mudancas": [
                        {
                            "texto": "A fila não trava mais.",
                            "url": "https://github.com/bia/bia/pull/1",
                        },
                        {
                            "texto": "Conserta a fila",
                            "url": "https://github.com/bia/bia/pull/2",
                        },
                    ],
                }
            ],
        )


def item(nome, cor, rodada, entraram="1 na última rodada"):
    return {
        "nome": nome,
        "cor": cor,
        "ultima_rodada": rodada,
        "entraram": entraram,
        "problema": cor != "verde",
    }


class Dinheiro(unittest.TestCase):
    def test_preco_em_qualquer_moeda_fica_de_fora(self):
        for texto in ("Custa € 9?", "São 9 euros.", "São 30 reais.", "Sobe 4 por mês."):
            self.assertIsNotNone(seu_dia.SENSIVEL.search(texto), texto)
        self.assertIsNone(seu_dia.SENSIVEL.search("Conferido com dados reais."))


class DinheiroNasMudancas(unittest.TestCase):
    def test_titulo_com_preco_nao_aparece_e_assunto_tecnico_fica(self):
        prs = [
            {
                "repository": {"name": "exemplo"},
                "number": n,
                "title": titulo,
                "url": "u",
            }
            for n, titulo in enumerate((
                "feat: plano de R$ 9",
                "fix: token do painel de saúde",
            ))
        ]
        textos = [m["texto"] for m in seu_dia.projetos(prs, {})[0]["mudancas"]]
        self.assertEqual(
            textos,
            [
                "Mudança que fala de dinheiro, veja no GitHub.",
                "Token do painel de saúde",
            ],
        )


class DinheiroNoTitulo(unittest.TestCase):
    def test_frase_limpa_nao_esconde_titulo_com_preco(self):
        pr = {"repository": {"name": "exemplo"}, "number": 1, "url": "u"}
        projetos = seu_dia.projetos(
            [{**pr, "title": "feat: plano de R$ 9"}], {"exemplo#1": "Plano novo."}
        )
        self.assertEqual(
            projetos[0]["mudancas"][0]["texto"],
            "Mudança que fala de dinheiro, veja no GitHub.",
        )


class Rodape(unittest.TestCase):
    def test_conta_cada_fonte_e_o_que_falhou_sem_nome_de_conversa(self):
        estado = {
            "atualizado": "2026-03-10T17:50:00+00:00",
            "fontes": [
                item("GitHub", "verde", "hoje às 06:00"),
                item("X", "vermelho", "ontem às 06:00"),
            ],
            "conversas": [
                item("caio", "amarelo", "ainda não rodou"),
            ]
            * 32,
        }
        zap = {"inteiras": 1, "parte": 3, "tentadas": 7}
        rodape = seu_dia.rodape(estado, AGORA, zap)
        self.assertEqual(
            rodape,
            [
                {"nome": "GitHub", "veio": 1, "de": 1, "nota": "1 na última rodada"},
                {"nome": "X", "veio": 0, "de": 1, "nota": "falhou ou não rodou hoje"},
                {
                    "nome": "WhatsApp",
                    "veio": 1,
                    "de": 32,
                    "nota": "inteiras hoje; 3 só em parte; 28 não entraram (25 ainda sem tentativa)",
                },
            ],
        )
        self.assertNotIn("caio", json.dumps(rodape))

    def test_sem_contagem_do_whatsapp_nao_inventa_numero(self):
        estado = {
            "atualizado": "2026-03-10T17:50:00+00:00",
            "fontes": [],
            "conversas": [item("bia", "verde", "hoje às 06:00")],
        }
        self.assertEqual(
            seu_dia.rodape(estado, AGORA, None),
            [{"nome": "WhatsApp", "veio": 0, "de": 1, "nota": "não consegui contar"}],
        )

    def test_painel_parado_ou_ausente_vira_falha_visivel(self):
        velho = {
            "atualizado": "2026-03-10T10:00:00+00:00",
            "fontes": [],
            "conversas": [],
        }
        for estado in (None, velho):
            self.assertEqual(
                seu_dia.rodape(estado, AGORA, None),
                [
                    {
                        "nome": "Coletor",
                        "veio": 0,
                        "de": 1,
                        "nota": "sem leitura do painel",
                    }
                ],
            )


class Gravar(unittest.TestCase):
    def test_troca_so_as_proprias_chaves(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp) / "seu-dia"
            seu_dia.gravar(pasta, DIA, {"resumo": {"a": 1}})
            arquivo = pasta / "2026-03-10.json"
            dados = json.loads(arquivo.read_text())
            dados["ideias"] = [{"id": "i1"}]
            arquivo.write_text(json.dumps(dados))
            seu_dia.gravar(pasta, DIA, {"resumo": {"a": 2}})
            dados = json.loads(arquivo.read_text())
            self.assertEqual(
                (dados["dia"], dados["resumo"], dados["ideias"]),
                ("2026-03-10", {"a": 2}, [{"id": "i1"}]),
            )
            self.assertEqual(arquivo.stat().st_mode & 0o777, 0o600)
            self.assertEqual(pasta.stat().st_mode & 0o777, 0o700)


if __name__ == "__main__":
    unittest.main()
