import os
import sys

RESPIRO_NOS_PODS = 1


def encurtar(crew, fila):
    antes = fila.recem_abertos

    def recem_abertos(lugar):
        if not str(lugar).startswith("pod-"):
            return antes(lugar)
        recentes = [m["name"] for m in crew.workers() if m.get("host") == lugar and m.get("started") and crew.minutes_since(m["started"]) < RESPIRO_NOS_PODS]
        return recentes + fila.ABERTAS_NA_RODADA.get(lugar, [])

    fila.recem_abertos = recem_abertos


def so_as_dos_pods(fila):
    todas = fila.ler_com_trava
    fila.ler_com_trava = lambda: [t for t in todas() if str(t["pedido"].get("host")).startswith("pod-")]
    fila.fechar_o_mais_antigo = lambda: None


def main(caminho_do_crew):
    sys.path.insert(0, os.path.dirname(caminho_do_crew))
    import crew

    encurtar(crew, crew.module("crew_fila"))
    so_as_dos_pods(crew.module("crew_fila"))
    sys.argv = [caminho_do_crew, "fila", "--andar"]
    crew.main()


if __name__ == "__main__":
    main(sys.argv[1])
