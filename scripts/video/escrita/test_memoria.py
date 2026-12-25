import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import pessoal
from scripts.video.escrita import conferencia, leitura, memoria, passiva, revisor, tabela

TRECHO = "The dough sleeps in a cold bowl. The yeast wakes up around noon."
PARES = [
    {"id": "a-1", "trecho": TRECHO, "nota_do_dono": "Liga as duas.", "tema": ["conectar"], "data": "2026-12-24T10:00", "depois": ["So it needs the yeast."]},
    {"id": "a-2", "trecho": "The oven is red.", "nota_do_dono": "Muda a cor.", "tema": "conteudo", "data": "2026-12-24T10:00", "depois": []},
    {"id": "a-3", "trecho": "x", "nota_do_dono": "Eu diria assim.", "tema": "jeito-dele", "tipo_nota": "diria", "data": "2026-12-24T11:00", "depois": ["Warm bread beats cold cake."]},
]
APROVADOS = [
    {"texto": ["The crust is a gift. The crumb pays the rent."], "data": "2026-12-24T09:00"},
    {"texto": ["Keep the old oven."], "data": "2026-12-24T09:00", "obs": "VENCIDO: ele mudou"},
    {"texto": ["The yeast wakes up around noon."], "data": "2026-12-24T09:00"},
]
SPEC = "# Spec\n\n## Metáfora\n\n- Palavras: wall, socket\n- Última cena: The lamp\n\n## Outra\n"
ROTEIRO = "### 1. The lamp\n\n**Fala**\n\n- The wall holds the bulb.\n\n### 2. The code\n\n**Fala**\n\n- {}\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(mock.patch.dict(os.environ, {pessoal.VARIAVEL: str(self.pasta)}))
        self.gravar("notas.json", {"pares": PARES, "aprovados": APROVADOS})
        self.gravar("expressoes.json", {"expressoes": [{"expressao": "it's going to rise and rise", "nota": "a-1"}]})

    def gravar(self, nome, dados):
        (self.pasta / "revisoes").mkdir(exist_ok=True)
        (self.pasta / "revisoes" / nome).write_text(json.dumps(dados), encoding="utf-8")

    def lida(self, spec=None):
        return memoria.carregar(str(self.pasta / "revisoes"), spec)[0]

    def avisos(self, texto, lida, tipo="roteiro"):
        frases = leitura.do_texto(texto, tipo=tipo)
        return [(a.onde, a.regra) for a in conferencia.conferir(frases, "en", memoria.ligar(tabela.do_tipo(tipo), lida)).avisos if a.regra in memoria.DA_MEMORIA]


class Notas(Base):
    def test_mutante_o_trecho_criticado_que_volta_igual_avisa_sem_olhar_caixa_nem_ponto(self):
        voltou = "You bake.\n\nthe dough sleeps in a cold bowl, the yeast WAKES up around noon"
        self.assertEqual(self.avisos(voltou, self.lida()), [("linha 3", "nota-atendida")])
        self.assertEqual(self.avisos(voltou, memoria.Memoria()), [])

    def test_mutante_so_uma_das_duas_frases_ou_nota_de_conteudo_passa(self):
        for texto in ("The dough sleeps in a cold bowl.", "The yeast wakes up around noon.", "The oven is red."):
            with self.subTest(texto):
                self.assertEqual(self.avisos(texto, self.lida()), [])

    def test_mutante_trecho_que_ele_aprovou_depois_da_nota_passa(self):
        nota = {"id": "b-1", "trecho": "Warm bread every time.", "nota_do_dono": "Muda.", "tema": "gancho", "data": "2026-12-24T10:00", "depois": ["Cold bread."]}
        for hora, esperado in (("09:00", [("linha 1", "nota-atendida")]), ("11:00", [])):
            with self.subTest(hora):
                self.gravar("notas.json", {"pares": [nota], "aprovados": [{"texto": ["Warm bread every time."], "data": f"2026-12-24T{hora}"}]})
                self.assertEqual(self.avisos("Warm bread every time.", self.lida()), esperado)

    def test_mutante_expressao_trocada_avisa_e_a_parecida_passa(self):
        self.assertEqual(self.avisos("The bread? It’s going to rise and rise.", self.lida()), [("linha 1", "expressao")])
        self.assertEqual(self.avisos("It's going to rise.", self.lida()), [])
        self.assertEqual(self.avisos("The bread? It’s going to rise and rise.", memoria.Memoria()), [])


class Metafora(Base):
    def acusados(self, segunda, spec=SPEC):
        arquivo = self.pasta / "spec.md"
        arquivo.write_text(spec, encoding="utf-8")
        return self.avisos(ROTEIRO.format(segunda), self.lida(str(arquivo)))

    def test_mutante_a_palavra_depois_da_ultima_cena_avisa_e_antes_ou_dentro_de_outra_passa(self):
        self.assertEqual(self.acusados("The dough sticks to the wall."), [("linha 11", "metafora")])
        self.assertEqual(self.acusados("The dough stays behind the firewall."), [])

    def test_mutante_cena_que_nao_existe_avisa_e_spec_pela_metade_e_erro(self):
        self.assertEqual(self.acusados("You bake.", SPEC.replace("The lamp", "The bulb")), [("linha 5", "metafora")])
        with self.assertRaises(memoria.ErroDaMemoria):
            self.acusados("You bake.", SPEC.replace("- Última cena: The lamp\n", ""))
        self.assertEqual(self.acusados("The dough sticks to the wall.", "# Spec\n"), [])


class FraseDele(Base):
    def separadas(self, texto, lida):
        frases = leitura.do_texto(texto, tipo="roteiro")
        achados = [revisor.Achado("unslop", f.texto, "x", "troque") for f in frases]
        respostas = tuple(revisor.Resposta("p-humano", "nao", f.texto, "x", "troque") for f in frases)
        return revisor.separar_as_dele(revisor.Revisao(achados, [], 0.0, respostas), frases, lida)

    def test_o_achado_na_frase_ditada_ou_aprovada_sai_da_conta_e_diz_que_fica(self):
        for texto in ("The crust is a gift.", "Warm bread beats cold cake."):
            with self.subTest(texto):
                revisao = self.separadas(texto, self.lida())
                self.assertEqual((revisao.achados, len(revisao.dele), revisao.respostas[0].melhor), ([], 1, revisor.FICA))
                self.assertIn(revisor.FICA, "\n".join(revisor.linhas("copy", revisao, "m")))

    def test_mutante_lista_vazia_frase_de_fora_vencida_ou_criticada_depois_continuam(self):
        self.assertEqual(len(self.separadas("The crust is a gift.", memoria.Memoria()).achados), 1)
        for texto in ("The bread is a testament.", "Keep the old oven.", "The yeast wakes up around noon."):
            with self.subTest(texto):
                self.assertEqual(len(self.separadas(texto, self.lida()).achados), 1)


class Carregar(Base):
    def test_a_chave_da_pasta_pessoal_vale_e_a_falta_dela_aparece(self):
        self.assertIn(memoria.CHAVE, memoria.carregar()[1])
        (self.pasta / "config.json").write_text(json.dumps({memoria.CHAVE: "revisoes"}), encoding="utf-8")
        lida, resumo = memoria.carregar()
        self.assertEqual((len(lida.notas), resumo), (2, "revisões: 2 notas, 2 frases dele, 1 expressões"))

    def test_mutante_arquivo_torto_ou_que_falta_e_erro_claro(self):
        self.gravar("torto.json", {"pares": [{"id": "sem-trecho"}]})
        for caminho in (self.pasta / "revisoes", self.pasta / "nao-existe.json"):
            with self.subTest(caminho.name), self.assertRaisesRegex(memoria.ErroDaMemoria, "revisões"):
                memoria.carregar(str(caminho))


class PassivaEmPortugues(unittest.TestCase):
    def test_o_agente_sem_artigo_tambem_e_quem_fez(self):
        for frase in ("A padaria foi invadida por clientes famintos.", "Os pães de 5 reais foram comprados por vizinhos em 3 dias.", "As taxas foram opostas por padeiros de três bairros."):
            with self.subTest(frase):
                self.assertIsNotNone(passiva.achar(frase, "pt"))
        self.assertEqual(passiva.ativa("O pão foi queimado por clientes.", "pt"), "Clientes queimaram o pão.")

    def test_mutante_por_de_tempo_causa_ou_meio_passa(self):
        for frase in ("O pão foi inventado para matar a fome.", "Foram cometidos erros.", "O pão é vendido por dia.", "O pedido foi enviado por engano.", "O forno foi escolhido por ser barato.", "A massa foi guardada por 3 dias."):
            with self.subTest(frase):
                self.assertIsNone(passiva.achar(frase, "pt"))


class AchadoDoRevisor(unittest.TestCase):
    TEXTO = "Write the recipe in AGENTS.md. It breaks in oven-queue.js. You use one oven, and also another oven."

    def ler(self, regra, frase, lado="copy"):
        return revisor.ler_resposta(json.dumps({"respostas": [], "achados": [{"regra": regra, "frase": frase, "porque": "x", "melhor": "Use one oven."}]}), self.TEXTO, lado)

    def test_arquivo_md_que_a_pessoa_tambem_tem_nao_e_detalhe_e_o_do_repo_dele_e(self):
        self.assertEqual([len(self.ler("escrita-detalhe", f).achados) for f in ("Write the recipe in AGENTS.md.", "It breaks in oven-queue.js.")], [0, 1])

    def test_duas_ferramentas_no_mesmo_papel_nao_ganham_troca(self):
        self.assertEqual(self.ler("p-ferramenta", "You use one oven, and also another oven.", "funcao").achados[0].melhor, "")


if __name__ == "__main__":
    unittest.main()
