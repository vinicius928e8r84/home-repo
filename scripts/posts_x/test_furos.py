import json
import unicodedata
import unittest
from datetime import timedelta
from unittest import mock

from scripts.posts_x import __main__ as linha_de_comando
from scripts.posts_x import fila, texto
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
        for escrito in ("leia claude.ai hoje", "leia claude.ai.", "loja em loja.com.br hoje", "veja exemplo.xyz hoje"):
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
        self.assertIn("já foram usados", self.votar(f"{numero}: Aprovar\n\n")[0])
        self.rodar()
        self.assertEqual((self.x.pedidos, self.post(numero)["estado"]), ([], "rascunho"))
        self.assertEqual(self.votar(f"rodada 2:\n{numero}: Aprovar"), [])

    def test_imagem_trocada_ou_apagada_antes_do_voto_nao_e_aprovada(self):
        for estragar in (lambda arquivo: arquivo.write_bytes(b"outra"), lambda arquivo: arquivo.unlink()):
            self.setUp()
            numero = self.por("um", imagem=self.png(), aprovado=False)
            estragar(self.pasta / "imagens" / self.post(numero)["imagem"])
            self.assertIn("imagem", self.votar(f"{numero}: Aprovar")[0])
            self.assertEqual(self.post(numero)["estado"], "rascunho")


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

    def test_o_coletor_dos_dois_meses_do_ciclo_entra(self):
        self.gastos(coletor=json.dumps({"gasto": {"2025-12": 3000, "2026-01": 1950}, "liberado": {}}))
        self.por("um")
        self.assertIn("teto", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_a_leitura_da_conta_e_reservada_antes(self):
        self.gastos(robo=1.95)
        self.por("um")
        self.assertIn("teto", self.rodar()[0])
        self.assertEqual(self.x.pedidos, [])

    def test_leitura_incompleta_tambem_e_cobrada(self):
        self.x.agora = AGORA - timedelta(hours=2)
        for n in range(101):
            self.x.publicar({"text": f"antigo {n}"})
        self.por("um")
        self.assertIn("não consegui ler", self.rodar()[0])
        self.assertAlmostEqual(fila.ler(self.pasta)["gasto"][CICLO], 0.1)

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
        with quebra, mock.patch.object(linha_de_comando, "avisar", avisos.append):
            self.assertRaises(KeyError, linha_de_comando.main, ["publicar"])
        self.assertEqual(avisos, ["o publicador do X quebrou (KeyError): nada foi repetido, veja o journal"])


del Base

if __name__ == "__main__":
    unittest.main()
