import argparse
import datetime
import os

from scripts.espera import causas, registros, simulador

CENARIOS = (("1 vaga extra, mesma velocidade", 1, 1.0), ("2 vagas extras, mesma velocidade", 2, 1.0),
            ("2 vagas extras, rodada extra 2 vezes mais lenta", 2, 2.0), ("2 vagas extras, rodada extra 3 vezes mais lenta", 2, 3.0))
ABRIR, CHEIA = "demora para abrir, com lugar livre", "tarefa na lista, com as máquinas cheias"
VAZIA = "máquina com vaga e sem fila"


def minutos(segundos):
    return round(segundos / 60)


def relatorio(pasta, ano, fuso, desde=0):
    corridas, descartadas = registros.ler_pesado(pasta)
    eventos = registros.ler_eventos(os.path.join(pasta, "pods.log"), ano, fuso)
    medidas = causas.medir(corridas, eventos)
    outra = causas.medir(corridas, eventos, pedidos_antes=1)
    vazia = medidas.pop(VAZIA)
    linhas = ["%d rodadas pesadas lidas, %d descartadas por espera inflada." % (len(corridas), descartadas), "", "Espera, em minutos-agente:"]
    linhas += ["%6d  %s" % (minutos(total), causa) for causa, total in sorted(medidas.items(), key=lambda par: -par[1])]
    linhas += ["", "À parte, em minutos de lugar vazio (ninguém esperava):", "%6d  %s" % (minutos(vazia), VAZIA)]
    linhas += ["", "O pods.log não guarda a hora em que cada tarefa foi pedida: as duas demoras contam a partir da última leva antes da abertura.",
               "Se todas viessem uma leva antes, as duas somariam %d em vez de %d." % tuple(minutos(m[ABRIR] + m[CHEIA]) for m in (outra, medidas))]
    antes = simulador.por_maquina(corridas, 0)
    real = sum(c["comeco"] - c["pediu"] for c in corridas)
    linhas += ["", "Fila pesada refeita no simulador (soma simples, sem juntar esperas do mesmo agente):", "%6d  o que aconteceu" % minutos(real),
               "%6d  simulador, sem vaga extra" % minutos(antes)]
    for nome, extras, folego in CENARIOS:
        depois = simulador.por_maquina(corridas, extras, folego, desde)
        linhas.append("%6d  %s (%d%% a menos)" % (minutos(depois), nome, round(100 * (antes - depois) / antes) if antes else 0))
    return "\n".join(linhas)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Soma, por causa, os minutos que os agentes esperaram. Só mostra totais.")
    parser.add_argument("pasta", help="pasta com pods.log e pesado-<máquina>.jsonl")
    parser.add_argument("--ano", type=int, default=datetime.date.today().year, help="ano do pods.log, que só grava dia e mês")
    parser.add_argument("--fuso", type=int, default=1, help="horas do pods.log à frente do UTC (padrão: 1)")
    parser.add_argument("--extras-desde", help="só dá vaga extra no simulador a partir desta hora (ex.: 2026-12-25T04:24:00+00:00)")
    a = parser.parse_args(argv)
    desde = datetime.datetime.fromisoformat(a.extras_desde).timestamp() if a.extras_desde else 0
    print(relatorio(os.path.expanduser(a.pasta), a.ano, a.fuso, desde))


if __name__ == "__main__":
    main()
