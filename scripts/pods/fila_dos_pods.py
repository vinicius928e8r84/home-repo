import fcntl
import json
import os
import sys

ABERTAS_JUNTAS = 5


def encurtar(fila):
    antes, vagas = fila.recem_abertos, fila.vagas_sem_respiro
    fila.recem_abertos = lambda lugar: fila.ABERTAS_NA_RODADA.get(lugar, []) if str(lugar).startswith("pod-") else antes(lugar)
    fila.vagas_sem_respiro = lambda leitura: max(ABERTAS_JUNTAS, vagas(leitura))


def so_as_dos_pods(fila):
    todas = fila.ler_com_trava
    fila.ler_com_trava = lambda: [t for t in todas() if str(t["pedido"].get("host")).startswith("pod-")]
    fila.fechar_o_mais_antigo = lambda: None


def gravar_sem_perder(uma):
    lido = {}

    def ler():
        livro = antes()
        lido.clear()
        lido.update(json.loads(json.dumps(livro)))
        return livro

    def gravar(livro):
        destino = uma.caminho_do_livro()
        with open(destino + ".trava-dos-pods", "a", encoding="utf-8") as trava:
            fcntl.flock(trava, fcntl.LOCK_EX)
            junto = {chave: valor for chave, valor in antes().items() if chave in livro or chave not in lido}
            junto.update({chave: valor for chave, valor in livro.items() if lido.get(chave) != valor})
            novo = "%s.%d.pods" % (destino, os.getpid())
            with open(novo, "w", encoding="utf-8") as f:
                json.dump(junto, f, ensure_ascii=False, indent=2, sort_keys=True)
            os.replace(novo, destino)

    antes, uma.ler_livro, uma.gravar_livro = uma.ler_livro, ler, gravar


def main(caminho_do_crew, *pedido):
    sys.path.insert(0, os.path.dirname(caminho_do_crew))
    import crew

    encurtar(crew.module("crew_fila"))
    so_as_dos_pods(crew.module("crew_fila"))
    gravar_sem_perder(crew.module("crew_uma_revisao"))
    sys.argv = [caminho_do_crew, *(pedido or ("fila", "--andar"))]
    crew.main()


if __name__ == "__main__":
    main(*sys.argv[1:])
