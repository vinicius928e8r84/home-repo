import unittest

from scripts.freios import rastro

LOG = (
    '10 execve("/usr/bin/python3", ["python3"], 0x1 /* 3 vars */) = 0\n'
    '10 clone(child_stack=NULL, flags=CLONE_VFORK|SIGCHLD <unfinished ...>\n'
    '11 chdir("/repo/sub") = 0\n'
    '11 openat(AT_FDCWD, "d\\303\\251.json", O_RDONLY|O_CLOEXEC <unfinished ...>\n'
    '10 <... clone resumed>) = 11\n'
    '11 <... openat resumed>) = 3\n'
    '11 newfstatat(AT_FDCWD, "x", 0x7ff, 0) = -1 ENOENT (No such file or directory)\n'
    '11 openat(3</repo/dir>, "y.txt", O_WRONLY|O_CREAT|O_TRUNC, 0666) = 4\n'
    '11 openat(AT_FDCWD, "/repo/lista", O_RDONLY|O_NONBLOCK|O_DIRECTORY) = 5\n'
    '11 openat(AT_FDCWD, "/repo/so-escrito", O_WRONLY) = 6\n'
    '11 execve("/nada/ffmpeg", ["ffmpeg"], 0x1 /* 3 vars */) = -1 ENOENT (No such file or directory)\n'
    '12 unlink("/repo/lixo") = 0\n'
    '--- SIGCHLD {si_signo=SIGCHLD} ---\n'
    '+++ exited with 0 +++\n'
)


def eventos(texto, raiz="/repo"):
    return rastro.interpretar(texto, raiz)


class TesteDoRastro(unittest.TestCase):
    def test_junta_chamadas_interrompidas_e_decodifica_o_nome(self):
        self.assertIn(("le", "/repo/sub/dé.json"), eventos(LOG))

    def test_o_chdir_do_filho_vale_para_os_caminhos_relativos_dele(self):
        self.assertIn(("existe", "/repo/sub/x", False, False), eventos(LOG))

    def test_cada_tipo_de_abertura(self):
        achados = eventos(LOG)
        self.assertIn(("cria", "/repo/dir/y.txt"), achados)
        self.assertIn(("lista", "/repo/lista"), achados)
        self.assertIn(("escreve", "/repo/so-escrito"), achados)

    def test_execucao_que_falhou_e_remocao_aparecem(self):
        achados = eventos(LOG)
        self.assertIn(("exec", "/nada/ffmpeg", False), achados)
        self.assertIn(("exec", "/usr/bin/python3", True), achados)
        self.assertIn(("cria", "/repo/lixo"), achados)

    def test_conexao_externa_conta_e_loopback_dns_e_socket_unix_nao(self):
        def conectar(endereco, porta=443, familia="AF_INET"):
            return eventos(f'1 connect(3<socket:[1]>, {{sa_family={familia}, sin_port=htons({porta}), sin_addr=inet_addr("{endereco}")}}, 16) = 0\n')
        self.assertEqual(conectar("203.0.113.9"), [("sempre", "rede: 203.0.113.9")])
        self.assertEqual(conectar("127.0.0.53", 53), [])
        self.assertEqual(conectar("127.0.0.1", 8000), [])
        self.assertEqual(eventos('1 connect(3, {sa_family=AF_UNIX, sun_path="/run/x"}, 16) = 0\n'), [])

    def test_sem_rede_tira_so_a_rede(self):
        entrada = [("sempre", "rede: 203.0.113.9"), ("sempre", "fchdir sem o caminho do descritor"), ("le", "/a")]
        self.assertEqual(rastro.sem_rede(entrada), entrada[1:])

    def test_fchdir_usa_o_caminho_do_descritor(self):
        texto = '5 fchdir(3</repo/outra>) = 0\n5 openat(AT_FDCWD, "a.txt", O_RDONLY) = 4\n'
        self.assertEqual(eventos(texto), [("le", "/repo/outra/a.txt")])
        self.assertEqual(eventos("5 fchdir(3) = 0\n"), [("sempre", "fchdir sem o caminho do descritor")])

    def test_log_sem_execucao_ou_ausente_e_ilegivel(self):
        self.assertIsNone(rastro.ler("/nao/existe", "/repo"))
        self.assertIsNone(rastro.ler("/dev/null", "/repo"))


if __name__ == "__main__":
    unittest.main()
