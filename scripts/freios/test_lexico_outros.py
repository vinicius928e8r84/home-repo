import unittest

from scripts.freios.lexico import achar_comentarios


class BaseDoLexico(unittest.TestCase):
    extensao = ""

    def confere(self, *casos):
        for texto, esperado in casos:
            with self.subTest(texto=texto):
                self.assertEqual(achar_comentarios(self.extensao, texto), esperado)


class TesteDoShell(BaseDoLexico):
    extensao = ".sh"

    def test_comentario_depois_de_cada_separador(self):
        for antes in (" ", "\t", "\n", ";", "&", "|", "(", ")", "{", "}", "<", ">"):
            texto = "echo" + antes + "# n"
            self.confere((texto, [(texto.count("\n") + 1, "# n")]))
        self.confere(("a#b # n", [(1, "# n")]), ("a##b # n", [(1, "# n")]), ("# n # m\nb", [(1, "# n # m")]))

    def test_aspas_escape_e_cifrao(self):
        self.confere(
            ("echo ' # a' # n", [(1, "# n")]),
            ('echo " # a" # n', [(1, "# n")]),
            ('echo "\\" # a" # n', [(1, "# n")]),
            ("echo 'a\n # b' # n", [(2, "# n")]),
            ('echo "a\n # b" # n', [(2, "# n")]),
            ("echo '' # n", [(1, "# n")]),
            ('echo "" # n', [(1, "# n")]),
            ("echo $'it\\'s # a' # n", [(1, "# n")]),
            ("echo $'' # n", [(1, "# n")]),
            ("echo \\' # n", [(1, "# n")]),
            ('echo \\" # n', [(1, "# n")]),
            ("echo $# # n", [(1, "# n")]),
            ("echo ${a# b} # n", [(1, "# n")]),
            ("echo ${a:-'} # n", [(1, "# n")]),
        )

    def test_cada_forma_de_heredoc(self):
        for abre in ("<<FIM", "<<-FIM", "<< FIM", "<<\t FIM", "<<'FIM'", '<<"FIM"', "<<- 'FIM'"):
            self.confere((f"cat {abre}\n# a\nFIM\n# n", [(4, "# n")]))
        for palavra in ("E", "_x", "Fim_2", "a9"):
            self.confere((f"cat <<{palavra}\n# a\n{palavra}\n# n", [(4, "# n")]))
        self.confere(("cat <<-FIM\n\t# a\n\tFIM\n# n", [(4, "# n")]))

    def test_o_heredoc_so_acaba_na_palavra_sozinha(self):
        self.confere(
            ("cat <<FIM\nFIMX\n# a\nXFIM\n# b\nFIM \n# n", [(7, "# n")]),
            ("cat <<FIM\n# a\n# b", []),
            ("cat <<-FIM\n# a\n\t\t FIM\n# n", [(4, "# n")]),
            ("cat <<FIM\n# a\nFIM\t\n# n", [(4, "# n")]),
            ("cat <<A <<B\n# a\nA\n# b\nB\n# n", [(6, "# n")]),
            ("cat <<A\n# a\nA\n# n\ncat <<A\n# a\nA\n# m", [(4, "# n"), (8, "# m")]),
        )

    def test_comentario_na_linha_que_abre_o_heredoc_conta(self):
        self.confere(("cat <<FIM # n\n# a\nFIM\n", [(1, "# n")]))

    def test_texto_com_tres_menores_nao_abre_heredoc(self):
        self.confere(("cat <<<FIM\n# n", [(2, "# n")]))


class TesteDoPowershell(BaseDoLexico):
    extensao = ".ps1"

    def test_blocos_e_linhas(self):
        self.confere(
            ("<# a\nb #> x # n", [(1, "<# a\nb #>"), (2, "# n")]),
            ("<# a #> <# b #>", [(1, "<# a #>"), (1, "<# b #>")]),
            ("<# sem fim\nx", [(1, "<# sem fim\nx")]),
            ("a#b # n", [(1, "# n")]),
        )

    def test_textos(self):
        self.confere(
            ("'a '' # b' # n", [(1, "# n")]),
            ('"a "" # b" # n', [(1, "# n")]),
            ('"a `" # b" # n', [(1, "# n")]),
            ("'' # n", [(1, "# n")]),
            ('"" # n', [(1, "# n")]),
            ("'a\n # b' # n", [(2, "# n")]),
        )

    def test_texto_de_varias_linhas(self):
        for quebra in ("\n", "\r\n"):
            for aspa in ("'", '"'):
                corpo = quebra.join([f"@{aspa}", "it's \" # a", f"{aspa}@ # n"])
                self.confere((corpo, [(3, "# n")]))


class TesteDoToml(BaseDoLexico):
    extensao = ".toml"

    def test_textos_e_comentarios(self):
        self.confere(
            ("a = 1# n\n# m", [(1, "# n"), (2, "# m")]),
            ('a = "b \\" # c" # n', [(1, "# n")]),
            ("a = 'b \\' # n", [(1, "# n")]),
            ("a = '' # n", [(1, "# n")]),
            ('a = "" # n', [(1, "# n")]),
            ("a = '# b' # n", [(1, "# n")]),
            ('a = """\n"b" # c\n""" # n', [(3, "# n")]),
            ("a = '''\nit's # c\n''' # n", [(3, "# n")]),
            ('a = """b""" # n\nc = """d"""', [(1, "# n")]),
            ("a = '''b''' # n\nc = '''d'''", [(1, "# n")]),
            ("a = 'b\n# n", [(2, "# n")]),
            ('a = "b\n# n', [(2, "# n")]),
            ('a = "b\n# n\nc = "d"', [(2, "# n")]),
            ("a = 'b\n# n\nc = 'd'", [(2, "# n")]),
        )


class TesteDoYaml(BaseDoLexico):
    extensao = ".yaml"

    def test_textos_e_comentarios(self):
        self.confere(
            ("# n", [(1, "# n")]),
            ("a:\t# n", [(1, "# n")]),
            ("a: b#c # n # m", [(1, "# n # m")]),
            ("a: 'it''s # b' # n", [(1, "# n")]),
            ('a: "b \\" # c" # n', [(1, "# n")]),
            ("a: '' # n", [(1, "# n")]),
            ('a: "" # n', [(1, "# n")]),
            ("a: 1\n\nb: 2 # n", [(3, "# n")]),
        )

    def test_cada_cabecalho_de_bloco(self):
        for cabecalho in ("|", ">", "|-", "|+", ">-", ">+", "|2", ">-2", "| "):
            for antes in ("a: ", "a:\t", "- "):
                self.confere((f"{antes}{cabecalho}\n  # b\n# n", [(3, "# n")]))

    def test_o_bloco_acaba_na_linha_com_o_recuo_da_chave(self):
        self.confere(
            ("a:\n  b: |\n    # x\n\n    # y\n  # n\n  c: 1 # m", [(6, "# n"), (7, "# m")]),
            ("a: |\n  # x\nb: |\n  # y\nc: 1 # n", [(5, "# n")]),
        )

    def test_comentario_mais_recuado_depois_do_bloco_conta(self):
        self.confere(("- run: |\n    x\n- with:\n    a: 1 # nota", [(4, "# nota")]))

    def test_comentario_no_cabecalho_do_bloco_conta(self):
        self.confere(("a: | # n\n  # b\n# m", [(1, "# n"), (3, "# m")]))


class TesteDoPython(BaseDoLexico):
    extensao = ".py"

    def test_o_texto_solto_vira_a_primeira_linha_dele(self):
        self.confere(
            ('"""\n  um\n  dois\n"""\n', [(1, "um")]),
            ("x = 1  # b\n'solto'\n# a\n", [(1, "# b"), (2, "solto"), (3, "# a")]),
            ("f()\n1\nNone\n...\n", []),
        )

    def test_erro_no_fim_nao_apaga_o_que_ja_foi_lido(self):
        for fim in ("x = (\n", "if x:\n    y\n  z\n", "x = '''\n"):
            self.confere(("# a\ny = 1  # b\n" + fim, [(1, "# a"), (2, "# b")]))

    def test_arquivo_com_byte_nulo_nao_quebra(self):
        self.confere(("# a\nx = '\0'\n", [(1, "# a")]))


if __name__ == "__main__":
    unittest.main()
