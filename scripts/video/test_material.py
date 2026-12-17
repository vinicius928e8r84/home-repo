import hashlib
import importlib.util
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video import material
from scripts.video.montar import comando
from scripts.video.montar.base import ErroDeMontagem

PADRAO = SimpleNamespace(legenda=SimpleNamespace(fonte="Noto Sans ExtraBold"), etiqueta=SimpleNamespace(fonte="Noto Sans Medium"))
FONTES = {"noto sans extrabold", "noto sans medium", "shantell sans"}


def sha(dados):
    return hashlib.sha256(dados).hexdigest()


def escrever(pasta, nome, dados=b"conteudo"):
    caminho = os.path.join(pasta, nome)
    with open(caminho, "wb") as arquivo:
        arquivo.write(dados)
    return caminho


def entrada(id_, *materiais):
    return {"id": id_, "materiais": [dict(m) for m in materiais]}


def achar(animacoes=(), visuais=()):
    return material.achados_dos_materiais(list(animacoes), list(visuais))


class Base(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.arquivo = escrever(self.pasta.name, "avatar.png")
        self.bom = {"arquivo": self.arquivo, "sha256": sha(b"conteudo"), "de_onde": "https://exemplo.org/avatar.png"}


class Trava(Base):
    def test_arquivo_presente_com_o_sha256_igual_passa(self):
        self.assertEqual(achar([entrada("a", self.bom)]), [])

    def test_o_mesmo_arquivo_em_duas_animacoes_aparece_uma_vez_com_as_duas(self):
        errado = {**self.bom, "arquivo": os.path.join(self.pasta.name, "falta.png")}
        achados = achar([entrada("a", errado), entrada("b", errado)], [entrada("v", errado)])
        self.assertEqual(len(achados), 1)
        self.assertIn("usado em animacoes/a, animacoes/b, visuais/v", achados[0])

    def test_sem_de_onde_a_mensagem_manda_perguntar_ao_dono(self):
        achados = achar([entrada("a", {"arquivo": "/nao/existe.png", "sha256": "ab"})])
        self.assertIn("pergunte ao dono", achados[0])

    def test_sha256_em_maiuscula_vale_o_mesmo(self):
        self.assertEqual(achar([entrada("a", {**self.bom, "sha256": self.bom["sha256"].upper()})]), [])

    def test_item_sem_materiais_nao_tem_o_que_conferir(self):
        self.assertEqual(achar([{"id": "a"}, {"id": "b", "materiais": "x"}]), [])
        self.assertEqual(material.contar_materiais([{"id": "a"}], []), 0)

    def test_fonte_instalada_passa_e_fonte_do_motion_so_vale_com_motion(self):
        self.assertEqual(material.fontes_ausentes(PADRAO, True, FONTES), [])
        self.assertEqual(material.fontes_ausentes(PADRAO, False, FONTES - {"shantell sans"}), [])

    @unittest.skipUnless(importlib.util.find_spec("PIL"), "sem PIL, a pasta de fontes não é lida")
    def test_a_pasta_de_fontes_do_repositorio_conta_como_instalada(self):
        self.assertIn("shantell sans", material.nomes_da_pasta(material.PASTA_DAS_FONTES))
        self.assertEqual(material.nomes_da_pasta(os.path.join(self.pasta.name, "nao-existe")), set())


class Mutantes(Base):
    def test_mutante_os_defeitos_reprovam_o_montar_para_e_o_material_certo_passa(self):
        self.assertEqual(achar([entrada("a", self.bom)]), [])
        pedidos = [entrada("a", self.bom)]
        with self.subTest("trocar um byte"):
            escrever(self.pasta.name, "avatar.png", b"conteudo!")
            self.assertIn("o sha256 do arquivo", achar(pedidos)[0])
        with self.subTest("sha256 vazio"):
            self.assertIn("sem sha256 gravado", achar([entrada("a", {**self.bom, "sha256": ""})])[0])
        with self.subTest("renomear o arquivo e o montar parar"):
            os.rename(self.arquivo, self.arquivo + ".velho")
            achados = achar(pedidos)
            self.assertIn(f"{self.arquivo}: o arquivo não existe na máquina", achados[0])
            self.assertIn("de onde vem: https://exemplo.org/avatar.png", achados[0])
            P = SimpleNamespace(pd=PADRAO, cfg={"aprovado": "aprovado.json"}, rel=lambda c: c)
            with mock.patch.object(material, "fontes_instaladas", return_value=FONTES), \
                    mock.patch.object(material, "listas_do_aprovado", return_value=(pedidos, [])), \
                    self.assertRaises(ErroDeMontagem) as erro:
                comando.exigir_material(P)
            self.assertIn("avatar.png", str(erro.exception))
        with self.subTest("fonte do motion que falta"):
            self.assertIn("fonte Shantell Sans: não está instalada", material.fontes_ausentes(PADRAO, True, FONTES - {"shantell sans"})[0])
        with self.subTest("material sem arquivo"):
            self.assertIn("(sem arquivo): o material não diz o arquivo", achar([entrada("a", {"sha256": "ab"})])[0])
        with self.subTest("o material de visuais também conta"):
            self.assertIn("usado em visuais/v", achar([], [entrada("v", {**self.bom, "sha256": ""})])[0])
        with self.subTest("o montar chama a conferência antes de gerar vídeo e não nos comandos livres"), \
                mock.patch.object(comando, "_modulo"), mock.patch.object(comando, "executar", return_value=0), \
                mock.patch.object(comando, "exigir_material", side_effect=ErroDeMontagem("falta")) as exigir:
            parte = escrever(self.pasta.name, "parte.json", b"{}")
            for etapa in ("tudo", "video", "final", "geo", "legendas", "som"):
                self.assertRaises(ErroDeMontagem, comando.montar, parte, etapa)
            for livre in comando.SEM_MATERIAL:
                comando.montar(parte, livre)
            self.assertEqual(exigir.call_count, 6)
        with self.subTest("o conferir roda a material-presente com --aprovado"):
            if importlib.util.find_spec("numpy"):
                from scripts.video.conferir import material_presente, principal
                c = SimpleNamespace(video="v.mp4", quer=lambda grupo: grupo == "material")
                with mock.patch.object(principal.aprovado, "ler"), mock.patch.object(material_presente, "conferir_material") as mat:
                    principal.etapa_do_aprovado(c, SimpleNamespace(aprovado="a.json", threads=2, ouvido=None), None)
                self.assertEqual(mat.call_count, 1)

    def test_mutante_renomear_o_arquivo_reprova_e_diz_qual_falta_e_de_onde_vem(self):
        os.rename(self.arquivo, self.arquivo + ".velho")
        achados = achar([entrada("credito", self.bom)])
        self.assertEqual(len(achados), 1)
        self.assertIn(f"{self.arquivo}: o arquivo não existe na máquina", achados[0])
        self.assertIn("usado em animacoes/credito", achados[0])
        self.assertIn("de onde vem: https://exemplo.org/avatar.png", achados[0])

    def test_mutante_trocar_um_byte_reprova_pelo_sha256(self):
        escrever(self.pasta.name, "avatar.png", b"conteudo!")
        achados = achar([], [entrada("logo", self.bom)])
        self.assertEqual(len(achados), 1)
        self.assertIn("o sha256 do arquivo", achados[0])
        self.assertIn("é outro arquivo no lugar", achados[0])
        self.assertIn("usado em visuais/logo", achados[0])

    def test_mutante_sha256_vazio_conta_como_ausente_mesmo_com_o_arquivo_la(self):
        for vazio in ("", None, "  "):
            with self.subTest(vazio):
                achados = achar([entrada("a", {**self.bom, "sha256": vazio})])
                self.assertEqual(len(achados), 1)
                self.assertIn("sem sha256 gravado", achados[0])

    def test_mutante_material_sem_arquivo_reprova(self):
        achados = achar([entrada("a", {"sha256": "ab"})])
        self.assertIn("(sem arquivo): o material não diz o arquivo", achados[0])

    def test_mutante_fonte_que_falta_reprova_e_diz_qual(self):
        achados = material.fontes_ausentes(PADRAO, True, FONTES - {"shantell sans"})
        self.assertEqual(len(achados), 1)
        self.assertIn("fonte Shantell Sans: não está instalada", achados[0])

    def test_mutante_o_montar_para_antes_de_montar_quando_falta_material(self):
        os.rename(self.arquivo, self.arquivo + ".velho")
        P = SimpleNamespace(pd=PADRAO, cfg={"aprovado": "aprovado.json", "motions": []}, rel=lambda c: c)
        listas = ([entrada("credito", self.bom)], [])
        with mock.patch.object(material, "fontes_instaladas", return_value=FONTES), \
                mock.patch.object(material, "listas_do_aprovado", return_value=listas), \
                self.assertRaises(ErroDeMontagem) as erro:
            comando.exigir_material(P)
        self.assertIn("material-presente: o montar parou antes de montar", str(erro.exception))
        self.assertIn("avatar.png", str(erro.exception))
        self.assertIn("https://exemplo.org/avatar.png", str(erro.exception))

    def test_mutante_o_montar_segue_quando_o_material_esta_todo_la(self):
        P = SimpleNamespace(pd=PADRAO, cfg={"aprovado": "aprovado.json"}, rel=lambda c: c)
        with mock.patch.object(material, "fontes_instaladas", return_value=FONTES), \
                mock.patch.object(material, "listas_do_aprovado", return_value=([entrada("a", self.bom)], [])):
            self.assertIsNone(comando.exigir_material(P))

    def test_mutante_aprovado_ilegivel_para_o_montar_com_erro_de_material(self):
        P = SimpleNamespace(pd=PADRAO, cfg={"aprovado": "aprovado.json"}, rel=lambda c: c)
        with mock.patch.object(material, "fontes_instaladas", return_value=FONTES), \
                mock.patch.object(material, "listas_do_aprovado", side_effect=ValueError("aprovado.json: ilegível")), \
                self.assertRaises(ErroDeMontagem) as erro:
            comando.exigir_material(P)
        self.assertIn("material-presente: aprovado.json: ilegível", str(erro.exception))


if __name__ == "__main__":
    unittest.main()
