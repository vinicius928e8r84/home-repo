import contextlib
import io
import json
import unittest

from scripts.aprender import fora_do_post, regras, seu_dia
from scripts.aprender.amostra import DIA, Amostra
from scripts.coletor import ideias

APP_FALSO = """import json, pathlib, sys
pedido = json.loads(pathlib.Path(sys.argv[2]).read_text())
pathlib.Path("recebido.json").write_text(json.dumps([sys.argv[1], pedido]))
"""


def ideia(numero, assunto, resumo="um resumo do que foi feito", privacidade="publico"):
    return {"id": numero, "criada_em": f"{DIA}T10:00:00+00:00", "assunto": assunto, "resumo": resumo, "fonte": ["ia:x"]} | {
        "formato_sugerido": "post", "privacidade": privacidade, "estado": "nova"
    }


def regra(numero, classe, texto, trecho):
    provas = [{"trecho": trecho, "data": DIA, "origem": "fala", "grupo": "g1"}]
    return {"id": numero, "classe": classe, "texto": texto, "vezes": 1, "grupos": ["g1"], "provas": provas, "contra": ""}


class SeuDia(Amostra):
    def setUp(self):
        super().setUp()
        self.escrever(self.pasta / "fuso.txt", "UTC")
        self.ideias(ideia("a1", "testar antes de publicar"), ideia("a2", "a berinjela da semana"))
        self.escrever(
            self.voz / "regras.jsonl",
            [
                regra("voz-1", "voz", "Começa pelo problema", "começa pelo problema"),
                regra("pensa-1", "pensa", "Prova antes de automatizar", "primeiro prova, depois automatiza"),
                regra("pensa-2", "pensa", "Guarda a berinjela", "guarda a berinjela"),
            ],
        )
        self.pedidos = []
        self.posts = [{"n": 1, "en": "Test before you post.", "pt": "Teste antes de publicar."}]
        self.app = self.videos / "app"
        self.escrever(self.app / "scripts/posts_x/__main__.py", APP_FALSO)
        self.escrever(self.app / "scripts/__init__.py", "")
        self.escrever(self.app / "scripts/posts_x/__init__.py", "")

    def ideias(self, *lidas):
        self.escrever(self.pasta / "ideias.jsonl", list(lidas))

    def modelo(self, pasta, dia, pedido):
        self.pedidos.append(pedido)
        return "```json\n" + json.dumps({"posts": self.posts}) + "\n```"

    def rodar(self, *argumentos):
        saida = io.StringIO()
        lista = [*argumentos, "--pasta", str(self.pasta), "--perfil", str(self.perfil), "--app", str(self.app)]
        with contextlib.redirect_stdout(saida):
            codigo = seu_dia.main(lista, self.modelo)
        return codigo, saida.getvalue().strip()

    def dia(self):
        arquivo = next((self.pasta / "seu-dia").glob("????-??-??.json"))
        return arquivo, json.loads(arquivo.read_text(encoding="utf-8"))

    def test_monta_sem_o_reservado_e_nao_chama_o_modelo_duas_vezes(self):
        self.assertEqual(self.rodar("montar")[0], 0)
        self.assertEqual(self.rodar("montar")[0], 0)
        arquivo, dados = self.dia()
        self.assertEqual([i["id"] for i in dados["ideias"]], ["a1"])
        self.assertEqual([i["id"] for i in dados["aprendi"]], ["voz-1", "pensa-1"])
        self.assertEqual(len(self.pedidos), 1)
        self.assertNotIn("berinjela", self.pedidos[0] + arquivo.read_text(encoding="utf-8"))
        self.assertEqual(arquivo.stat().st_mode & 0o777, 0o600)

    def test_post_longo_ou_reservado_nao_entra(self):
        for ruim in ({"en": "a" * 281, "pt": "ok, curto"}, {"en": "Short one.", "pt": "a berinjela chegou"}, {"en": "", "pt": "vazio"}):
            self.posts = [{"n": 1} | ruim]
            self.rodar("montar")
            self.assertEqual(self.dia()[1]["ideias"], [], ruim)

    def test_o_formato_sugerido_chega_com_o_motivo_e_o_inventado_nao(self):
        for dito, esperado in (("vídeo de 8 a 15 s", ("vídeo de 8 a 15 s", seu_dia.FORMATOS["vídeo de 8 a 15 s"])), ("carrossel", ("post", None)), (["thread"], ("post", None))):
            self.posts = [{"n": 1, "en": "Test first.", "pt": "Teste antes.", "formato": dito}]
            [item] = self.montadas()
            self.assertEqual((item["formato"], item.get("porque_formato")), esperado, dito)

    def test_o_pedido_manda_falar_com_uma_pessoa_e_diz_quando_cada_formato_serve(self):
        self.rodar("montar")
        self.assertIn("UMA pessoa só, que tem aquele problema agora", self.pedidos[0])
        for nome, quando in seu_dia.FORMATOS.items():
            self.assertIn(f"- {nome}: {quando}", self.pedidos[0])

    def test_ideia_ja_mostrada_em_outro_dia_nao_volta(self):
        self.escrever(self.pasta / "seu-dia/2026-01-01.json", {"dia": "2026-01-01", "ideias": [{"id": "a1", "estado": "nova"}]})
        self.rodar("montar")
        hoje = max((self.pasta / "seu-dia").glob("????-??-??.json"))
        self.assertEqual(json.loads(hoje.read_text(encoding="utf-8")).get("ideias", []), [])
        self.assertEqual(self.pedidos, [])

    def test_preserva_o_que_o_painel_escreveu(self):
        self.rodar("montar")
        arquivo, dados = self.dia()
        self.escrever(arquivo, dados | {"resumo": ["andou"]})
        self.rodar("descartar", "a1")
        self.assertEqual(self.dia()[1]["resumo"], ["andou"])

    def test_guardar_vira_rascunho_no_app_uma_vez(self):
        self.rodar("montar")
        codigo, frase = self.rodar("guardar", "a1")
        self.assertEqual((codigo, frase.startswith("Guardado no app como rascunho")), (0, True))
        comando, pedido = json.loads((self.app / "recebido.json").read_text(encoding="utf-8"))
        self.assertEqual((comando, pedido), ("incluir", [{"partes": ["Test before you post."], "origem": "conversa privada"}]))
        self.assertEqual(ideias.ler(self.pasta)[0]["estado"], "rascunho")
        self.assertEqual(self.rodar("guardar", "a1"), (0, "Esse item já foi respondido."))

    def test_app_que_recusa_deixa_a_ideia_como_estava(self):
        self.rodar("montar")
        self.escrever(self.app / "scripts/posts_x/__main__.py", "raise SystemExit('quebrou')")
        self.assertEqual(self.rodar("guardar", "a1"), (1, "o app não aceitou o rascunho"))
        self.assertEqual(self.dia()[1]["ideias"][0]["estado"], "nova")

    def test_so_o_sim_muda_o_perfil(self):
        self.rodar("montar")
        antes = self.perfil.read_text(encoding="utf-8")
        self.assertEqual(self.rodar("nao", "voz-1")[0], 0)
        self.assertEqual(self.rodar("sim", "pensa-1")[0], 0)
        self.assertEqual(self.perfil.read_text(encoding="utf-8"), antes)
        marcas = {r["id"]: r.get("perfil") for r in map(json.loads, (self.voz / "regras.jsonl").read_text(encoding="utf-8").splitlines())}
        self.assertEqual((marcas["voz-1"], marcas["pensa-1"]), ("recusada", "aceita"))

    def test_sim_na_regra_de_voz_entra_no_perfil(self):
        self.rodar("montar")
        self.assertEqual(self.rodar("sim", "voz-1"), (0, "Regra aceita."))
        self.assertIn("- Começa pelo problema", self.perfil.read_text(encoding="utf-8"))

    def test_regra_recusada_nao_sai_no_corte(self):
        recusada = regra("r", "pensa", "Turquesa lilás", "x") | {"perfil": "recusada"}
        novas = [regra(str(n), "pensa", f"Regra {n}", "x") | {"grupos": ["a", "b"]} for n in range(regras.TETOS["pensa"] + 1)]
        ficam = regras.cortar([recusada, *novas])
        self.assertIn(recusada, ficam)
        self.assertEqual(len(ficam), regras.TETOS["pensa"] + 1)

    def da_voz(self, numero, texto="Teste antes do codigo", trecho="o teste falha primeiro", origens=("fala",)):
        provas = [{"trecho": trecho, "data": f"2026-02-0{n}", "origem": origem, "grupo": "g1"} for n, origem in enumerate(origens, 1)]
        return {"id": numero, "ideia": texto, "formato": "post", "vezes": 1, "grupos": ["g1"], "provas": provas}

    def banco_da_voz(self, *lidas):
        self.escrever(self.pasta / "ideias/da-voz.jsonl", list(lidas))

    def montadas(self):
        for arquivo in (self.pasta / "seu-dia").glob("????-??-??.json"):
            arquivo.unlink()
        self.assertEqual(self.rodar("montar")[0], 0)
        return self.dia()[1].get("ideias", [])

    def test_a_mesma_ideia_nos_dois_bancos_entra_uma_vez_e_descartada_nao_volta(self):
        self.ideias(ideia("a1", "testar antes de publicar"))
        self.banco_da_voz(self.da_voz("a1"))
        self.posts = [{"n": n, "en": f"Post number {n}.", "pt": f"Post numero {n}."} for n in (1, 2)]
        self.assertEqual([(i["id"], i["de"]) for i in self.montadas()], [("a1", "o teste falha primeiro")])
        self.ideias(ideia("a1", "testar antes de publicar") | {"estado": "descartada"})
        self.assertEqual(self.montadas(), [])

    def test_a_data_e_a_do_registro_de_onde_a_ideia_saiu(self):
        registro = {"id": "ia:x", "fonte": "ia", "data": "2026-02-01T10:00:00+00:00", "texto": "x"}
        self.escrever(self.pasta / "bruto/ia.jsonl", [registro])
        [item] = self.montadas()
        self.assertEqual((item["data"], item.get("anotada"), item.get("zap")), ("2026-02-01", None, None))
        (self.pasta / "bruto/ia.jsonl").unlink()
        [item] = self.montadas()
        self.assertEqual((item["data"], item["anotada"]), (DIA, True))

    def test_numero_em_formato_errado_nao_derruba(self):
        for numero in ([1], {}, "1"):
            self.posts = [{"n": numero, "en": "Test first.", "pt": "Teste antes."}]
            self.assertEqual(self.montadas(), [], numero)

    def test_marca_a_conversa_do_whatsapp_mesmo_que_nao_seja_a_ultima_prova(self):
        self.ideias()
        self.banco_da_voz(self.da_voz("v1", origens=("zap", "fala")))
        [item] = self.montadas()
        self.assertEqual((item["data"], item["zap"]), ("2026-02-02", "2026-02-01"))
        self.ideias(ideia("a1", "testar antes de publicar"))
        self.banco_da_voz()
        self.escrever(self.pasta / "bruto/whatsapp.jsonl", [{"id": "ia:x", "fonte": "whatsapp", "data": "2026-02-03T10:00:00Z", "texto": "x"}])
        self.assertEqual(self.montadas()[0]["zap"], "2026-02-03")

    def test_saude_dinheiro_cliente_e_intimo_ficam_fora_na_entrada_e_na_saida(self):
        ruins = [
            "minha pressao subiu essa semana", "tomei antibiotico e fui trabalhar", "faturei dez mil esse mes com o app",
            "meu lucro caiu esse mes", "fechei contrato com uma empresa nova", "estou me sentindo muito sozinho",
        ]
        for ruim in ruins:
            for campos in ({"texto": ruim}, {"trecho": ruim}):
                self.ideias()
                self.banco_da_voz(self.da_voz("v1", **campos))
                self.pedidos = []
                self.assertEqual((self.montadas(), self.pedidos), ([], []), campos)
        self.ideias(ideia("a1", "testar antes de publicar"))
        self.banco_da_voz()
        for saida in [*ruins, "My blood pressure went up.", "We made $ 900 with it.", "Signed a new client today.", "Feeling lonely lately."]:
            for lingua in ("en", "pt"):
                self.posts = [{"n": 1, "en": "Test first.", "pt": "Teste antes."} | {lingua: saida}]
                self.assertEqual(self.montadas(), [], saida)
        self.assertIn("se houver dúvida, não escreva", self.pedidos[-1])
        self.assertFalse(fora_do_post.fora("prefiro escrever o teste antes do codigo"))

    def test_frase_dele_reservada_derruba_a_ideia_limpa(self):
        self.ideias()
        self.banco_da_voz(self.da_voz("v1", trecho="a berinjela chegou cedo"))
        self.assertEqual((self.montadas(), self.pedidos), ([], []))

    def test_no_maximo_tres_e_o_mesmo_dia_nao_pergunta_de_novo(self):
        self.ideias(*[ideia(f"a{n}", f"testar a parte {n} antes") for n in range(5)])
        self.posts = [{"n": n, "en": f"Post number {n}.", "pt": f"Post numero {n}."} for n in range(1, 6)]
        self.assertEqual(len(self.montadas()), 3)
        self.rodar("montar")
        self.assertEqual(len(self.pedidos), 1)

    def test_id_que_nao_existe(self):
        self.rodar("montar")
        self.assertEqual(self.rodar("sim", "outra"), (1, "Não achei esse item."))


if __name__ == "__main__":
    unittest.main()
