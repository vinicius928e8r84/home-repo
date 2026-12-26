import os
import sys

ABERTAS_JUNTAS = 5


def encurtar(fila):
    antes, vagas, de_antes = fila.recem_abertos, fila.vagas_sem_respiro, {}

    def abertos_nesta_rodada(lugar):
        abertos = antes(lugar)
        if not str(lugar).startswith("pod-"):
            return abertos
        return [nome for nome in abertos if nome not in de_antes.setdefault(lugar, abertos)]

    fila.recem_abertos = abertos_nesta_rodada
    fila.vagas_sem_respiro = lambda leitura: max(ABERTAS_JUNTAS, vagas(leitura))


def so_as_dos_pods(fila):
    todas = fila.ler_com_trava
    fila.ler_com_trava = lambda: [t for t in todas() if str(t["pedido"].get("host")).startswith("pod-")]
    fila.fechar_o_mais_antigo = lambda: None


def main(caminho_do_crew, *pedido):
    sys.path.insert(0, os.path.dirname(caminho_do_crew))
    import crew

    encurtar(crew.module("crew_fila"))
    so_as_dos_pods(crew.module("crew_fila"))
    sys.argv = [caminho_do_crew, *(pedido or ("fila", "--andar"))]
    crew.main()


if __name__ == "__main__":
    main(*sys.argv[1:])
