import json
import unittest

from scripts.aprender import __main__ as servico
from scripts.aprender import barrar, fontes, seca
from scripts.aprender.amostra import AGORA, DIA, LISTAS, Amostra

FALSA = "ghp" + "_" + "a1B2c3D4e5F6g7H8i9J0"
COLADAS = (
    "> palavras que outra pessoa mandou para ele",
    "# Relatório\nfeito por um programa",
    "**Resultado**: feito",
    "linha um do artigo de outra pessoa\n" * 40,
)
AVISOS = ("[mesa] o dono abriu a página", "[time] terminou a tarefa", "<system-reminder> lembrete automático")
CODIGO = ("```\nx = 1\n```", "$ rm arquivo.txt", "git push origin main", "def somar(a, b):\n    return a")
SEGREDOS = (f"o token é {FALSA}", "a senha do wifi é batata-frita", "Xk9mQ2pl7", "usa [segredo] para entrar")
CONTATOS = ("manda para pessoa@example.com", "meu cpf é 123.456.789-09", "liga no +55 11 98888-7777")
INTIMO = "comi abacaxi com a girafa"
SENHA_SEM_E = ("coloca a senha girassol azul", "as senhas ficam no caderno", "new password girassol azul")
CODIGO_DITO = ("o código que chegou foi quatro oito dois um", "codigo: três, sete, nove")
EM_ALGARISMOS = ("código 4 8 2 1", "o código é 4, 8, 2, 1", "codigo 48-21")
POR_EXTENSO = ("código quarenta e oito vinte e um", "código quatro oito e dois um")
PIN = ("meu pin quatro oito dois um", "meu pin 4 8 2 1", "o PIN do cartão ficou 4821")
QUASE = ("o código ficou com um erro", "um dois três testando", "apertei o pin no mapa", "o código da linha 12", "o código subiu quarenta e oito por cento", "código com um erro e dois avisos")
DELE = ("o teste falha primeiro", "[imagem] olha esse botão torto", "bora, [pessoa] resolve amanhã", "versão 0.4.59 saiu")


class Barrar(Amostra):
    def test_o_que_nao_e_dele_ou_tem_segredo_e_barrado_com_o_motivo(self):
        for textos, motivo in (
            (COLADAS, barrar.COLADO),
            (AVISOS, barrar.AVISO),
            (CODIGO, barrar.CODIGO),
            (SEGREDOS, barrar.SEGREDO),
            (CONTATOS, barrar.CONTATO),
            (("https://exemplo.invalido/a",), barrar.LINK),
        ):
            for texto in textos:
                self.assertEqual(barrar.motivo(texto), motivo, texto[:40])

    def test_senha_sem_e_e_codigo_ditado_por_extenso_sao_barrados(self):
        for texto in (*SENHA_SEM_E, *CODIGO_DITO):
            self.assertEqual(barrar.motivo(texto), barrar.SEGREDO, texto)
        for texto in QUASE:
            self.assertEqual(barrar.motivo(texto), "", texto)

    def test_codigo_e_pin_ditados_de_outros_jeitos_sao_barrados(self):
        for texto in (*EM_ALGARISMOS, *POR_EXTENSO, *PIN):
            with self.subTest(texto=texto):
                self.assertEqual(barrar.motivo(texto), barrar.SEGREDO)

    def test_cada_lista_privada_vale_no_seu_lugar(self):
        for texto in ("comi Abacaxi hoje", "vi uma girafa"):
            self.assertEqual(barrar.motivo(texto), barrar.INTIMO, texto)
        self.assertEqual(barrar.motivo("vamos de xadrez"), "")
        self.assertEqual(barrar.motivo("vamos de xadrez", de_conversa=True), barrar.INTIMO)
        self.assertEqual(barrar.motivo("[repassado] olha isso"), barrar.ENCAMINHADA)
        self.assertEqual(barrar.motivo("abacaxizeiro"), "")
        self.assertEqual(barrar.motivo("duas Berinjélas"), "")
        self.assertEqual(barrar.motivo("uma Berinjéla"), barrar.RESERVADO)

    def test_sem_alguma_das_listas_o_filtro_para(self):
        self.addCleanup(barrar.definir, LISTAS)
        for parte in barrar.PARTES_DAS_LISTAS:
            with self.subTest(parte=parte), self.assertRaises(barrar.SemListas):
                barrar.definir(LISTAS | {parte: []})
        with self.assertRaises(barrar.SemListas):
            barrar.carregar(self.pasta / "nenhuma")
        with self.assertRaises(barrar.SemListas):
            barrar.motivo("o teste passou")

    def test_a_fala_dele_passa(self):
        for texto in DELE:
            self.assertEqual(barrar.motivo(texto), "", texto)


class Triagem(Amostra):
    def aceitas(self, **mais):
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA, **mais)
        unidades, barradas = fontes.triagem(leitura)
        return [(u["origem"], u["dele"]) for u in unidades], barradas

    def mesa(self, nome, *linhas):
        self.escrever(self.barra.parent / nome, list(linhas))

    def test_fala_de_terceiro_intima_e_segredo_nao_passam_por_nenhuma_fonte(self):
        ruins = [COLADAS[0], SEGREDOS[0], INTIMO]
        self.falas(*ruins)
        self.mesa("conversa-do-dono.jsonl", *[{"tipo": "mensagem", "hora": f"{DIA}T10:00", "texto": t} for t in ruins])
        self.mesa("respostas-do-dono.jsonl", *[{"tipo": "resposta", "hora": f"{DIA}T10:00", "resposta": t} for t in ruins])
        unidades, barradas = self.aceitas()
        self.assertEqual(unidades, [])
        self.assertEqual(sum(barradas.values()), 9)

    def test_mensagem_de_outra_pessoa_no_whatsapp_nao_passa(self):
        self.falas("frase que outra pessoa escreveu", tipo="zap_outro")
        self.assertEqual(self.aceitas(zap=True)[0], [])

    def test_a_conversa_com_o_chief_entra_so_com_o_que_ele_disse(self):
        self.mesa(
            "conversa-do-dono.jsonl",
            {"tipo": "mensagem", "hora": f"{DIA}T10:00", "texto": "quero isso mais curto"},
            {"tipo": "resposta", "de": "chief", "hora": f"{DIA}T10:01", "texto": "pode deixar comigo"},
        )
        self.assertEqual(self.aceitas()[0], [("chief", ["quero isso mais curto"])])

    def test_opcao_nossa_que_ele_so_aceitou_nao_e_a_voz_dele(self):
        self.mesa(
            "respostas-do-dono.jsonl",
            {"hora": f"{DIA}T10:00", "pergunta": "Juntar agora?", "aprovou": "Juntar depois do teste", "resposta": "Juntar depois do teste"},
        )
        escolha = {"tipo": "escolha", "texto": "Respostas do dono: opção escrita por nós", "comentarios": ["muito comprido"]}
        muda = {"tipo": "escolha", "texto": "Respostas do dono: outra opção nossa"}
        self.escrever(self.pasta / "filtrado" / f"{DIA}.jsonl", [escolha, muda])
        unidades, barradas = self.aceitas()
        self.assertEqual(unidades, [("escolha", ["muito comprido"])])
        self.assertEqual(barradas[("resposta", barrar.NOSSO)], 1)
        self.assertEqual(barradas[("escolha", barrar.NOSSO)], 1)

    def test_post_nosso_publicado_nao_conta_como_dele(self):
        nosso = "rascunho que a gente escreveu sobre testes que falham primeiro"
        self.escrever(self.pasta / "posts/leva-1.json", {"posts": [{"texto": nosso}]})
        posts = [{"formato": "post", "data": f"{DIA}T10:00:00Z", "texto": t} for t in (nosso + "!", "esse eu escrevi sozinho")]
        self.escrever(self.pasta / "catalogo.jsonl", posts)
        unidades, barradas = self.aceitas()
        self.assertEqual(unidades, [("postou", ["esse eu escrevi sozinho"])])
        self.assertEqual(barradas[("postou", barrar.NOSSO)], 1)

    def test_notas_das_versoes_novas_do_roteiro_e_da_pagina_cega_entram(self):
        nota = {"texto": "essa frase soa a robô", "em": 1772000000000, "pedacos": [{"texto": "trecho do roteiro"}]}
        self.escrever(self.videos / "roteiro-v5/revisao-do-v5/estado.json", {"notas": {"a": nota}})
        self.escrever(self.videos / "roteiro-cego/notas-do-dono.md", "# Notas\nTexto do chief.\n\n- quero [mesmo] um exemplo real\n")
        dele = [u[1] for u in self.aceitas()[0]]
        self.assertEqual(dele, [["essa frase soa a robô"], ["quero um exemplo real"]])


class Fontes(Amostra):
    def test_o_sobrenome_solto_de_terceiro_tambem_e_trocado(self):
        self.escrever(self.pasta / "terceiros.txt", "Fulana Beltrana Sicrana\n")
        self.assertEqual(fontes.limpador(self.pasta)("a Sicrana respondeu"), "a [pessoa] respondeu")

    def test_parte_de_nome_que_e_palavra_comum_nao_e_trocada(self):
        self.escrever(self.pasta / "terceiros.txt", "Turquesa Beltrana\n")
        self.assertEqual(fontes.limpador(self.pasta)("a Beltrana viu a turquesa"), "a [pessoa] viu a turquesa")

    def test_do_video_so_entra_o_que_ele_falou_fora_do_roteiro(self):
        trecho = {"inicio_s": 1.0, "fim_s": 3.0, "palavras": 2, "comeca": "cena turquesa"}
        sessao = {"sessao": f"{DIA}_10-00", "fala_fora_do_roteiro": [trecho]}
        self.escrever(self.videos / "gravacao-x/tomadas.json", {"sessoes": [sessao]})
        palavras = [{"s": 0.0, "w": "roteiro"}, {"s": 1.0, "w": "cena"}, {"s": 2.0, "w": "turquesa"}, {"s": 4.0, "w": "roteiro"}]
        self.escrever(self.videos / f"tomadas-p2-trabalho/{DIA}_10-00.json", {"palavras": palavras})
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA)
        self.assertEqual([u["dele"] for u in fontes.gerais(leitura)], [["cena turquesa"]])

    def test_post_e_reply_dele_entram_mesmo_antigos(self):
        post = {"formato": "resposta", "data": "2025-01-02T10:00:00Z", "texto": "resposta antiga que eu escrevi"}
        self.escrever(self.pasta / "catalogo.jsonl", [post])
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA)
        self.assertEqual([u["origem"] for u in fontes.gerais(leitura)], ["postou"])


class Conversa(Amostra):
    def conversa(self, *mensagens, brutas=()):
        base = {"tipo": "zap", "conversa": "c1", "data": f"{DIA}T10:00:00Z"}
        registros = [base | {"id": str(n)} | dito for n, dito in enumerate(mensagens)]
        self.escrever(self.pasta / "filtrado" / f"{DIA}.jsonl", registros)
        self.escrever(self.pasta / "bruto/whatsapp.jsonl", [base | dito for dito in brutas])
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA, zap=True)
        return [u["dele"][0] for u in fontes.gerais(leitura)]

    def test_sensivel_tira_as_vizinhas_e_nao_o_dia_inteiro(self):
        perto = {"texto": "turquesa e lilás", "data": f"{DIA}T10:05:00Z"}
        longe = {"texto": "o teste passou", "data": f"{DIA}T15:00:00Z"}
        self.assertEqual(self.conversa({"texto": "vamos de xadrez"}, perto, longe), ["o teste passou"])

    def test_reservado_tambem_tira_as_vizinhas(self):
        perto = {"texto": "turquesa e lilás", "data": f"{DIA}T10:05:00Z"}
        self.assertEqual(self.conversa({"texto": "a berinjela chegou"}, perto), [])

    def test_intima_que_so_existe_no_bruto_tira_as_vizinhas(self):
        brutas = [{"id": "b1", "texto": "abacaxi de novo"}]
        self.assertEqual(self.conversa({"texto": "ficou como estava"}, brutas=brutas), [])

    def test_encaminhada_nao_e_palavra_dele(self):
        self.assertEqual(barrar.motivo("[Forwarded] olha isso"), barrar.ENCAMINHADA)


class Sessoes(Amostra):
    def ditos(self, falas):
        sessoes = self.videos / "sessoes"
        parte = {"type": "toolCall", "name": "bash", "arguments": {"command": "head bruto/whatsapp.jsonl"}}
        leu = [{"message": {"role": "assistant", "content": [parte]}}]
        self.escrever(sessoes / "--casa-worktrees-leu--/leu.jsonl", leu)
        self.escrever(sessoes / "--casa-worktrees-limpa--/limpa.jsonl", [])
        self.escrever(sessoes / "--casa--/chief.jsonl", leu)
        base = {"tipo": "fala"}
        registros = [
            base | {"id": f"ia:{sessao}:{n}", "texto": texto, "data": f"{DIA}T{hora}:00Z"}
            for n, (sessao, texto, hora) in enumerate(falas)
        ]
        self.escrever(self.pasta / "filtrado" / f"{DIA}.jsonl", registros)
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA, sessoes=sessoes)
        return [dito for u in fontes.gerais(leitura) for dito in u["dele"]]

    def test_sessao_de_worker_que_leu_whatsapp_sai_sozinha_e_a_do_chief_fica(self):
        falas = [("leu", "fala do worker que leu", "09:00"), ("limpa", "fala do worker limpo", "10:00"),
                 ("chief", "o teste falha primeiro", "11:00")]
        self.assertEqual(self.ditos(falas), ["fala do worker limpo", "o teste falha primeiro"])

    def test_da_sessao_do_chief_entra_so_o_que_o_dono_digitou(self):
        maquina = (
            "[time] agora são dez", "[mesa] o dono abriu a página", "[rotina] rodada feita", "[resumo] do dia",
            "[chief] chief: siga", "[voz-diaria] terminei", "The conversation history before this point was compacted",
            "Leia o arquivo brief.md e siga", "Ordem do Dono: rode tudo", "<task-notification>pronto</task-notification>",
        )
        falas = [("chief", texto, f"{hora:02}:00") for hora, texto in enumerate(maquina, 1)]
        falas.append(("chief", "quero a prévia antes\n[time] agora são onze", "20:00"))
        self.assertEqual(self.ditos(falas), ["quero a prévia antes"])

    def test_fala_ao_chief_passa_pelo_filtro_do_whatsapp_com_as_vizinhas(self):
        falas = [("chief", "partida de xadrez às nove", "09:00"), ("chief", "já vejo isso aí", "09:05"),
                 ("chief", "o teste passou", "15:00")]
        self.assertEqual(self.ditos(falas), ["o teste passou"])


class Seca(Amostra):
    def test_a_rodada_seca_conta_sem_chamar_o_modelo_e_guarda_o_que_iria(self):
        self.falas("o teste falha primeiro", SEGREDOS[0])
        leitura = fontes.Leitura(self.pasta, self.videos, self.barra, AGORA)
        numeros = seca.medir(leitura)
        self.assertEqual(numeros["iriam"], {"fala": 1})
        self.assertEqual(numeros["barradas"], {f"fala: {barrar.SEGREDO}": 1})
        self.assertGreater(numeros["tokens_estimados"], 0)
        guardado = (self.voz / "seca.jsonl").read_text()
        self.assertNotIn(FALSA, guardado + json.dumps(numeros))
        self.assertFalse((self.voz / "gasto.json").exists())


class Perfil(unittest.TestCase):
    def test_a_proposta_de_perfil_vai_ao_chief(self):
        self.assertIn("chief", servico.pergunta_do_perfil("linha")[-3:])
        self.assertNotIn("dono", servico.pergunta_do_perfil("linha")[-3:])


if __name__ == "__main__":
    unittest.main()
