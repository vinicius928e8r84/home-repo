import json
import unittest

from scripts.aprender import ditado, fontes, perfil
from scripts.aprender.amostra import DIA
from scripts.aprender.test_rodada import ComModelo

PADROES = {"apps": "(?i)cofre", "motivos": {"saúde": r"\bgripe\b"}, "puxam": ["saúde"]}
BOA = "a gente prova primeiro e automatiza depois"


def fala(numero, texto, app="editor", hora="10:00"):
    return {"id": numero, "data": f"{DIA} {hora}:00.000 +00:00", "app": app, "texto": texto}


def regra(pedido):
    if "ditou por voz" not in pedido:
        return '{"regras": []}'
    item = {"classe": "pensa", "texto": "Provar antes de automatizar", "provas": [{"n": 1, "trecho": "prova primeiro"}]}
    return json.dumps({"regras": [item]})


class Ditado(ComModelo):
    def setUp(self):
        super().setUp()
        self.escrever(self.pasta / "ditado.json", PADROES)
        self.escrever(self.pasta / "fuso.txt", "UTC")

    def ditados(self, *linhas):
        self.escrever(self.pasta / "wispr/ficaram-pc.jsonl", list(linhas))

    def textos(self):
        return [u["dele"][0] for u in ditado.unidades(self.pasta, fontes.limpador(self.pasta))]

    def test_filtra_de_novo_e_respeita_o_apagado(self):
        self.ditados(
            fala("a", BOA),
            fala("b", "estou com gripe hoje de novo", hora="12:00"),
            fala("c", "essa vizinha de horário fica fora", hora="12:05"),
            fala("d", "isto foi dito num app barrado", app="Cofre", hora="14:00"),
            fala("e", "a berinjela chegou nesta manhã", app="outro", hora="15:00"),
            fala("f", "este ele mandou apagar da lista", hora="16:00"),
        )
        self.escrever(self.pasta / "wispr/apagados.txt", "f\n")
        self.assertEqual(self.textos(), [BOA])

    def test_apagado_sensivel_continua_barrando_o_vizinho(self):
        sensivel = fala("b", "estou com gripe hoje de novo", hora="12:00")
        vizinha = fala("c", "essa vizinha de horário fica fora", hora="12:05")
        self.ditados(sensivel, vizinha, fala("a", BOA))
        self.escrever(self.pasta / "wispr/apagados.txt", "b\n")
        self.assertEqual(self.textos(), [BOA])
        self.ditados(vizinha, fala("a", BOA))
        self.escrever(self.pasta / "wispr/apagados-focos.jsonl", [{"id": "b", "app": "editor", "data": sensivel["data"]}])
        self.assertEqual(self.textos(), [BOA])

    def test_id_numerico_apagado_fica_fora(self):
        self.ditados(fala(7, BOA))
        self.escrever(self.pasta / "wispr/apagados.txt", "7\n")
        self.assertEqual(self.textos(), [])

    def test_linha_sem_campo_nao_derruba_a_leitura(self):
        self.ditados({"id": "z"}, fala("a", BOA))
        self.assertEqual(self.textos(), [BOA])

    def muitos(self):
        self.ditados(*(fala(str(n), f"frase numero {'x' * 1900} {'y' * n}", hora="10:00") for n in range(1, 80)))

    def apagar_tudo(self):
        self.escrever(self.pasta / "wispr/apagados.txt", "".join(f"{n}\n" for n in range(1, 80)))

    def test_apagar_durante_o_primeiro_lote_para_os_seguintes(self):
        self.muitos()

        def responder(pedido):
            if "ditou por voz" in pedido:
                self.apagar_tudo()
            return '{"regras": []}'

        self.rodar(responder, "--com-wispr")
        self.assertEqual(sum("ditou por voz" in p for p in self.pedidos), 1)

    def test_apagar_antes_da_segunda_tentativa_nao_reenvia(self):
        self.muitos()

        def responder(pedido):
            if "ditou por voz" in pedido:
                self.apagar_tudo()
                return "isto não é o formato"
            return '{"regras": []}'

        self.rodar(responder, "--com-wispr")
        self.assertEqual(sum("ditou por voz" in p for p in self.pedidos), 1)
        self.assertIn("apagado durante a rodada", " ".join(self.avisos))

    def test_sem_o_sim_no_comando_o_ditado_nao_vai_ao_modelo(self):
        self.ditados(fala("a", BOA))
        self.rodar(regra)
        self.assertNotIn(BOA, "".join(self.pedidos))

    def test_sem_os_padroes_nada_do_ditado_vai_ao_modelo(self):
        self.ditados(fala("a", BOA))
        (self.pasta / "ditado.json").unlink()
        self.rodar(regra, "--com-wispr")
        self.assertNotIn(BOA, "".join(self.pedidos))
        self.assertIn("ditado.json", self.avisos[0])

    def test_vira_proposta_no_dia_sem_tocar_no_perfil(self):
        self.ditados(fala("a", BOA))
        antes = self.perfil.read_text(encoding="utf-8")
        self.rodar(regra, "--com-wispr")
        dia = json.loads(next((self.pasta / "seu-dia").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual([(i["regra"], i["frase"], i["estado"]) for i in dia["aprendi"]], [("Provar antes de automatizar", "prova primeiro", "proposta")])
        self.assertNotIn("ideias", dia)
        self.assertEqual(self.perfil.read_text(encoding="utf-8"), antes)
        self.assertEqual(sum("ditou por voz" in p for p in self.pedidos), 1)
        self.rodar(regra, "--com-wispr")
        self.assertEqual(sum("ditou por voz" in p for p in self.pedidos), 1)

    def test_no_maximo_tres_lotes_por_dia(self):
        self.ditados(*(fala(str(n), f"frase numero {'x' * 1900} {'y' * n}", hora="10:00") for n in range(1, 80)))
        self.rodar(regra, "--com-wispr")
        self.assertEqual(sum("ditou por voz" in p for p in self.pedidos), ditado.LOTES_POR_DIA)

    def test_regra_de_ditado_fica_fora_da_proposta_semanal(self):
        provas = [{"trecho": "x", "data": DIA, "origem": "wispr", "grupo": g} for g in "abc"]
        guardada = {"id": "v", "classe": "voz", "texto": "Fala curto", "vezes": 3, "grupos": list("abc"), "provas": provas, "contra": ""}
        self.assertEqual(perfil.candidatas([guardada], ""), [])
        guardada["provas"] = [p | {"origem": "post"} for p in provas]
        self.assertEqual(len(perfil.candidatas([guardada], "")), 1)


if __name__ == "__main__":
    unittest.main()
