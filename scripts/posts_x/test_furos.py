import json
import unicodedata
import unittest
from datetime import timedelta
from unittest import mock

from scripts.coletor import x_leitura
from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import fila, publicar, texto
from scripts.posts_x.test_publicar import AGORA, DEPOIS, Base

CICLO = "2025-12-20"


class LinkEAcento(Base):
    def cai_depois_e_retoma(self, escrito):
        numero = self.por(escrito)
        self.mexer(lambda e: fila.liberar_link(e, numero, self.pasta) if "." in escrito[:-1] else None)
        self.x.falhas["post"] = ["cai_depois"]
        self.rodar()
        self.retomar(numero)
        self.rodar(DEPOIS)
        return numero

    def test_link_encurtado_pelo_x_nao_sai_duas_vezes(self):
        for escrito in ("leia claude.ai hoje", "leia claude.ai.", "loja em loja.com.br hoje", "veja exemplo.xyz hoje", "veja exemplo.com?ref=x hoje",
                        "leia https://pt.wikipedia.org/wiki/Rede_(arte) hoje"):
            self.setUp()
            numero = self.cai_depois_e_retoma(escrito)
            self.assertEqual((len(self.x.postados()), self.post(numero)["estado"]), (1, "publicado"), escrito)

    def test_dominio_fora_da_lista_pede_o_sim_do_link(self):
        self.por("veja exemplo.xyz hoje")
        self.assertIn("sim para o link", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_acento_em_duas_partes_nao_sai_duas_vezes(self):
        numero = self.cai_depois_e_retoma(unicodedata.normalize("NFD", "são três mãos"))
        self.assertEqual((len(self.x.postados()), self.post(numero)["estado"]), (1, "publicado"))

    def test_a_comparacao_ignora_como_o_acento_foi_digitado(self):
        self.assertEqual(texto.igual(unicodedata.normalize("NFD", "três mãos")), texto.igual("três mãos"))


class Votos(Base):
    def votar(self, votos):
        return self.mexer(lambda e: fila.aplicar_votos(e, votos, self.pasta, AGORA - timedelta(hours=1)))

    def test_mudar_sem_texto_e_aprovar_com_nota_nao_publicam(self):
        for voto in ("Mudar", 'Mudar: ""', 'Aprovar: "troca a palavra tal"', "Talvez"):
            self.setUp()
            numero = self.por("um", aprovado=False)
            self.assertEqual(len(self.votar(f"Votos dos posts do X:\n{numero}: {voto}")), 1, voto)
            self.assertEqual((self.post(numero)["estado"], self.post(numero)["partes"]), ("rascunho", ["um"]), voto)

    def test_mudar_sem_texto_tira_a_aprovacao_antiga(self):
        numero = self.por("um")
        self.votar(f"{numero}: Mudar")
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))

    def test_dois_votos_diferentes_para_o_mesmo_post_param(self):
        numero = self.por("um", aprovado=False)
        self.assertIn("dois votos", self.votar(f"{numero}: Não\n{numero}: Aprovar")[0])
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))

    def test_voto_ja_usado_nao_aprova_de_novo(self):
        numero = self.por("um", aprovado=False)
        self.votar(f"{numero}: Aprovar")
        self.mexer(lambda e: fila.desfazer(e, numero))
        for arquivo in (f"{numero}: Aprovar", f"rodada 1:\n{numero}: Aprovar\nrodada 2:"):
            self.assertIn(f"{numero}#3", self.votar(arquivo)[0])
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))
        self.assertEqual(self.votar(f"{numero}#3: Aprovar"), [])

    def test_o_sim_de_um_pedido_novo_vale_na_mesma_pagina(self):
        numero = self.por("um")
        self.assertIn(f"{numero}#2", self.rodar(AGORA + timedelta(days=3))[0])
        self.assertEqual(self.votar(f"{numero}#2: Aprovar"), [])
        self.assertEqual(self.post(numero)["estado"], "aprovado")

    def test_arquivo_repetido_nao_derruba_o_que_ja_esta_aprovado(self):
        numero = self.por("um", aprovado=False)
        self.votar(f"{numero}: Aprovar")
        self.assertIn("pedido antigo", self.votar(f"{numero}: Aprovar")[0])
        self.assertEqual(self.post(numero)["estado"], "aprovado")

    def test_linha_de_voto_sem_numero_de_post_avisa(self):
        self.assertIn("sem número", self.votar("o do áudio: Não")[0])

    def test_o_pedido_antigo_junto_do_novo_nao_atrapalha(self):
        numero = self.por("um")
        self.rodar(AGORA + timedelta(days=3))
        ambos = f"{numero}: Aprovar\n{numero}#2: Aprovar"
        self.assertEqual((self.votar(ambos), self.post(numero)["estado"]), ([], "aprovado"))
        self.votar(ambos)
        self.assertEqual(self.post(numero)["estado"], "aprovado")

    def test_o_nao_de_qualquer_pedido_vale_junto_do_sim_novo(self):
        numero = self.por("um")
        self.rodar(AGORA + timedelta(days=3))
        self.assertIn("dois votos", self.votar(f"{numero}: Não\n{numero}#2: Aprovar")[0])
        self.assertEqual(self.post(numero)["estado"], "rascunho")

    def test_nao_ou_mudar_durante_a_duvida_valem_depois_do_retomar(self):
        for voto, falha, fim in (("Não", "cai", "recusado"), ("Não", "cai_depois", "recusado"), ("Mudar", "cai", "rascunho"), ("Mudar", "cai_depois", "parado"), ('Mudar: "não é isso"', "cai", "rascunho")):
            self.setUp()
            numero = self.por("um", "dois")
            self.x.falhas["post"] = [falha]
            self.rodar()
            self.assertIn("anotei", self.votar(f"{numero}: {voto}")[0])
            self.retomar(numero)
            saidas = len(self.x.no_ar)
            self.rodar(DEPOIS + timedelta(hours=1))
            self.assertEqual((self.post(numero)["estado"], len(self.x.no_ar)), (fim, saidas), (voto, falha))

    def test_desfazer_tira_do_recusado_e_pede_um_sim_novo(self):
        numero = self.por("um", aprovado=False)
        self.votar(f"{numero}: Não")
        self.mexer(lambda e: fila.desfazer(e, numero))
        self.assertIn(f"{numero}#2", self.votar(f"{numero}: Aprovar")[0])
        self.assertEqual((self.votar(f"{numero}#2: Aprovar"), self.post(numero)["estado"]), ([], "aprovado"))

    def test_sim_sem_numero_avisa_mas_nao_para(self):
        self.por("um")
        self.assertNotIn("parei tudo", " ".join(self.votar("o do áudio: Aprovar")))
        self.rodar()
        self.assertEqual(len(self.x.postados()), 1)

    def test_nao_sem_numero_para_tudo(self):
        for solta in ("o do áudio: não", "NÃO publica o do áudio", "o do áudio: Não", "o do áudio: nao", "Nao publica o do áudio"):
            self.setUp()
            numero = self.por("um")
            self.assertIn("parei tudo", self.votar(solta.replace("o do áudio", numero[:-1]))[0], solta)
            self.rodar()
            self.assertEqual(self.x.pedidos, [], solta)

    def test_imagem_trocada_ou_apagada_antes_do_voto_nao_e_aprovada(self):
        for estragar in (lambda arquivo: arquivo.write_bytes(b"outra"), lambda arquivo: arquivo.unlink()):
            self.setUp()
            numero = self.por("um", imagem=self.png(), aprovado=False)
            estragar(self.pasta / "anexos" / self.post(numero)["anexo"])
            self.assertIn("anexo", self.votar(f"{numero}: Aprovar")[0])
            self.assertEqual(self.post(numero)["estado"], "rascunho")


    def test_mudar_recusado_nao_deixa_o_original_aprovado(self):
        numero = self.por("original")
        self.assertIn("não aprovado", self.votar(f'{numero}#2: Mudar: "texto novo!"')[0])
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))

    def test_mudar_de_pedido_antigo_nao_aprova_e_tira_o_sim(self):
        numero = self.por("um")
        self.assertIn(f"{numero}#2", self.votar(f'{numero}: Mudar: "outro"')[0])
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["partes"]), ([], ["um"]))
        self.assertEqual(self.post(numero)["estado"], "rascunho")

    def test_nao_escrito_de_outro_jeito_tira_a_aprovacao(self):
        for voto in ("- {}: Não", "{} : Não", "{} Não", "**{}**: Não", "Post {}: Não", '"{}": Não', "_{}_: Não", 'Não "{}"', "{}: não"):
            self.setUp()
            numero = self.por("um")
            self.assertIn("não entendi", self.votar(voto.format(numero))[0], voto)
            self.rodar()
            self.assertEqual(self.x.pedidos, [], voto)

    def test_voto_em_post_que_nao_aceita_mais_avisa(self):
        numero = self.por("um")
        self.rodar()
        self.assertIn("publicado", self.votar(f"{numero}: Não")[0])
        self.assertIn("não há", self.votar("01-01-0123abcd: Aprovar")[0])

    def test_linha_de_sim_usada_nao_volta_dentro_de_outro_arquivo(self):
        um, dois = self.por("um", aprovado=False), self.por("dois", aprovado=False)
        self.votar(f"{um}: Aprovar")
        self.mexer(lambda e: fila.desfazer(e, um))
        self.assertIn("pedido antigo", self.votar(f"{um}: Aprovar\n{dois}: Aprovar")[0])
        self.assertEqual((self.post(um)["estado"], self.post(dois)["estado"]), ("rascunho", "aprovado"))

    def test_retomar_com_sim_de_mais_de_24_h_pede_um_novo(self):
        numero = self.por("um")
        self.x.falhas["post"] = [(403, "nao pode")]
        self.rodar()
        muito_depois = AGORA + timedelta(days=40)
        self.assertIn("novo sim", self.retomar(numero, muito_depois))
        self.rodar(muito_depois)
        self.assertEqual((len(self.x.postados()), self.post(numero)["estado"]), (1, "rascunho"))


class Parado(Base):
    def test_ja_saiu_vale_para_post_parado(self):
        numero = self.por("um", "dois")
        self.x.falhas["post"] = [(403, "nao pode")]
        self.rodar()
        self.retomar(numero, ja_saiu="999")
        self.rodar(DEPOIS + timedelta(minutes=31))
        mandados = [corpo["text"] for corpo in self.x.postados()]
        self.assertEqual((mandados, self.post(numero)["enviados"][0]), (["um", "dois"], "999"))


    def test_ja_saiu_repetido_nao_pula_parte(self):
        numero = self.por("um", "dois")
        self.x.falhas["post"] = [(403, "nao pode")]
        self.rodar()
        self.retomar(numero, ja_saiu="999")
        self.x.falhas["post"] = [(403, "nao pode")]
        self.rodar(DEPOIS + timedelta(minutes=31))
        self.assertIn("já está anotado", self.retomar(numero, ja_saiu="999"))
        self.assertEqual(self.post(numero)["enviados"], ["999"])


class Avisos(Base):
    def test_duvida_e_lembrada_uma_vez_por_dia(self):
        self.por("um")
        self.x.falhas["post"] = ["cai"]
        self.assertEqual(len(self.rodar()), 1)
        self.assertEqual(self.rodar(AGORA + timedelta(minutes=5)), [])
        amanha = AGORA + timedelta(days=1)
        self.assertIn("ainda em dúvida", self.rodar(amanha)[0])
        self.assertEqual(self.rodar(amanha + timedelta(minutes=5)), [])

    def test_aviso_que_nao_chegou_vai_de_novo(self):
        chegou, mandados = [False, True], []

        def avisar(mensagem):
            mandados.append(mensagem)
            return chegou.pop(0)

        publicador = mock.patch("scripts.posts_x.publicar.rodar", side_effect=[["parou"], []])
        pasta = mock.patch.object(fila, "PASTA", self.pasta)
        with pasta, publicador, mock.patch.object(linha_de_comando, "avisar", avisar):
            linha_de_comando.main(["publicar"])
            linha_de_comando.main(["publicar"])
        self.assertEqual(mandados, ["parou", "parou"])


class ConversaPrivada(Base):
    def test_sem_a_marca_legivel_o_post_nao_sai(self):
        self.assertRaises(ValueError, self.por, "um", origem=None)
        self.assertRaises(ValueError, self.por, "um", origem="privada?")
        numero = self.por("um", origem=fila.PRIVADA, aprovado=False)
        aviso = self.mexer(lambda e: fila.aplicar_votos(e, f"{numero}: Aprovar", self.pasta, AGORA))
        self.assertIn("veio de conversa privada", aviso[0])
        self.rodar()
        self.assertEqual(self.x.pedidos, [])
        sim = f"{numero}: Aprovar (veio de conversa privada)"
        self.assertEqual(self.mexer(lambda e: fila.aplicar_votos(e, sim, self.pasta, AGORA)), [])
        self.mexer(lambda e: fila.achar(e, numero).update(origem="aberta"))
        self.assertIn("não é o que foi aprovado", self.rodar()[0])
        self.mexer(lambda e: fila.achar(e, numero).update(origem="??", estado="aprovado"))
        self.assertIn("sem a origem", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_marca_em_post_de_origem_aberta_nao_aprova(self):
        numero = self.por("um", aprovado=False)
        aviso = self.mexer(lambda e: fila.aplicar_votos(e, f"{numero}: Aprovar (veio de conversa privada)", self.pasta, AGORA))
        self.assertIn("não bate", aviso[0])

    def test_post_so_com_link_e_recusado(self):
        self.assertIn("só link", texto.problemas("claude.ai")[0])


class NaMaoETeto(Base):
    def gastos(self, robo=0.0, coletor=None):
        self.mexer(lambda e: e["gasto"].update({CICLO: robo}))
        if coletor is not None:
            (self.pasta.parent / "bruto").mkdir(exist_ok=True)
            (self.pasta.parent / "bruto/x-estado.json").write_text(coletor)

    def test_o_que_ele_postou_antes_de_aprovar_tambem_e_visto(self):
        self.x.agora = AGORA - timedelta(hours=3)
        self.x.publicar({"text": "um"})
        numero = self.por("um")
        self.assertIn("já estava na conta", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "publicado"))

    def test_o_que_ele_postou_dias_atras_com_o_rascunho_ja_criado_nao_sai_de_novo(self):
        numero = self.por("um")
        self.mexer(lambda e: fila.achar(e, numero).update(criado_em=(AGORA - timedelta(days=4)).isoformat()))
        self.x.agora = AGORA - timedelta(days=3)
        self.x.publicar({"text": "um"})
        self.assertIn("já estava na conta", self.rodar()[0])
        self.assertEqual(self.x.postados(), [])

    def test_o_teto_soma_o_ciclo_de_20_a_20(self):
        self.gastos(robo=1.99)
        numero = self.por("um")
        self.assertIn("teto", self.rodar()[0])
        self.retomar(numero)
        virou = AGORA.replace(day=20)
        self.mexer(lambda e: fila.achar(e, numero).update(quando=virou.isoformat()))
        self.assertEqual(self.rodar(virou), [])
        self.assertEqual(len(self.x.postados()), 1)

    def test_o_coletor_que_passou_da_cota_entra(self):
        self.gastos(coletor=json.dumps({"gasto": {CICLO: 4950}, "liberado": {}}))
        self.por("um")
        self.assertIn("teto", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_o_coletor_tambem_conta_de_20_a_20(self):
        persona = self.pasta.parent
        (persona / "bruto").mkdir(exist_ok=True)
        (persona / "bruto/x-estado.json").write_text(json.dumps({"gasto": {"2025-12": 576}, "liberado": {}}))
        caderno = x_leitura.Caderno(persona)
        em_dezembro, em_janeiro = x_leitura.ciclo_de(AGORA.replace(day=5)), x_leitura.ciclo_de(AGORA)
        self.assertEqual((em_dezembro, em_janeiro), (CICLO, CICLO))
        self.assertEqual(caderno.restam(CICLO), x_leitura.TETO_DO_CICLO - 576)

    def test_liberar_o_coletor_nao_passa_dos_5_somando_o_publicador(self):
        persona = self.pasta.parent
        (persona / "bruto").mkdir(exist_ok=True)
        self.gastos(robo=1.8)
        caderno = x_leitura.Caderno(persona)
        caderno.gastar(CICLO, 2900)
        caderno.liberar(CICLO)
        self.assertEqual(caderno.restam(CICLO), 300)

    def test_contagem_por_mes_de_janeiro_vale_no_ciclo_corrente(self):
        (self.pasta.parent / "bruto").mkdir(exist_ok=True)
        (self.pasta.parent / "bruto/x-estado.json").write_text(json.dumps({"gasto": {"2026-01": 40}, "liberado": {}}))
        self.assertEqual(x_leitura.Caderno(self.pasta.parent).gasto(CICLO), 40)

    def test_a_leitura_da_conta_e_reservada_antes(self):
        self.gastos(robo=1.95)
        self.por("um")
        self.assertIn("teto", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def encher_a_conta(self, quantos):
        self.x.agora = AGORA - timedelta(hours=2)
        for n in range(quantos):
            self.x.publicar({"text": f"antigo {n}"})

    def test_conta_com_mais_de_uma_pagina_ainda_publica(self):
        self.encher_a_conta(201)
        self.por("um")
        self.assertEqual(self.rodar(), [])
        self.assertEqual((len(self.x.postados()), [rota for rota, _ in self.x.pedidos].count("leitura")), (1, 3))
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"][CICLO], 0.201 + 0.015)

    def test_texto_igual_na_segunda_pagina_nao_sai_de_novo(self):
        self.x.agora = AGORA - timedelta(hours=3)
        self.x.publicar({"text": "um"})
        self.encher_a_conta(100)
        numero = self.por("um")
        self.assertIn("já estava na conta", self.rodar()[0])
        self.assertEqual((self.x.postados(), self.post(numero)["estado"]), ([], "publicado"))

    def test_conta_que_nao_acaba_para_em_vez_de_girar(self):
        with mock.patch.object(publicar, "PAGINAS_DA_CONTA", 2):
            self.encher_a_conta(201)
            self.por("um")
            self.assertIn("não consegui ler", self.rodar()[0])
        self.assertEqual(self.x.postados(), [])

    def test_leitura_incompleta_tambem_e_cobrada(self):
        self.gastos(robo=1.795)
        self.encher_a_conta(101)
        self.por("um")
        self.assertIn("não consegui ler", self.rodar()[0])
        self.assertEqual(self.x.postados(), [])
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"][CICLO], 1.795 + 0.1)

    def test_o_mesmo_post_lido_no_mesmo_dia_e_cobrado_uma_vez(self):
        self.x.agora = AGORA - timedelta(hours=2)
        self.x.publicar({"text": "antigo"})
        self.por("um")
        self.por("dois")
        self.rodar()
        self.rodar(AGORA + timedelta(minutes=30))
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"][CICLO], 0.001 + 0.015 + 0.001 + 0.015)

    def test_gasto_do_coletor_estragado_avisa_e_nao_envia(self):
        self.gastos(coletor="{quebrado")
        self.por("um")
        self.assertIn("x-estado.json", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_publicador_que_quebra_avisa(self):
        avisos = []
        quebra = mock.patch("scripts.posts_x.publicar.rodar", side_effect=KeyError("x"))
        outras = mock.patch("scripts.posts_x.redes.rodar", return_value=["aviso das redes"])
        with quebra, outras, mock.patch.object(linha_de_comando, "avisar", lambda aviso: avisos.append(aviso) or True):
            self.assertRaises(KeyError, linha_de_comando.main, ["publicar"])
        self.assertEqual(avisos, ["o publicador do X quebrou (KeyError): nada foi repetido, veja o journal", "aviso das redes"])

    def test_publicar_confere_o_que_saiu_no_x_depois_de_publicar(self):
        ordem, avisos = [], []
        publicou = mock.patch("scripts.posts_x.publicar.rodar", lambda: ordem.append("publicou") or ["do X"])
        conferiu = mock.patch("scripts.posts_x.conferir.pendentes", lambda pasta: ordem.append(pasta) or ["conferido"])
        outras = mock.patch("scripts.posts_x.redes.rodar", return_value=[])
        pasta = mock.patch.object(fila, "PASTA", self.pasta)
        with publicou, conferiu, outras, pasta, mock.patch.object(linha_de_comando, "avisar", lambda aviso: avisos.append(aviso) or True):
            linha_de_comando.main(["publicar"])
        self.assertEqual((ordem, avisos), (["publicou", self.pasta], ["do X", "conferido"]))


del Base

if __name__ == "__main__":
    unittest.main()
