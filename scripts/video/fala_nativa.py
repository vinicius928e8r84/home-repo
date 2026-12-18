import argparse
import json
import sys

from scripts.freios import saida_utf8
from scripts.video import voz, voz_novas, voz_texto
from scripts.video.voz_marcas import chave
from scripts.video.voz_texto import Achado

REGRA = "ligacao"
USO = """Camada de fala nativa do mapa de prosódia: o que o código acha no texto da frase sobre como um nativo a diz corrida.

Cada entrada do prosodia.json ganha "ligacoes" (pares de palavras que ligam: consoante final e vogal na mesma oração, "look at"),
"reducoes" (formas cheias que a fala corrida reduz: "want to" soa "wanna") e "contracoes" (forma cheia que o dono contrai: "there is" vira "there's").
Com --propor ARQUIVO, grava as entradas com a camada preenchida; o que já está marcado fica como está.
A conferência reprova frase com ligação possível e nenhuma marcada, e frase escrita com forma cheia onde o dono contrai.
Sai com 0 sem acusação e com 1 quando há alguma."""


def contracoes_possiveis(frase):
    achou = [(m.start("forma"), curta, m.group("forma")) for curta, padrao in voz_texto.CONTRACOES for m in padrao.finditer(frase)]
    return [{"cheia": forma, "curta": curta} for _posicao, curta, forma in sorted(achou)]


def camada(frase):
    return {
        "ligacoes": [list(par) for par in voz_novas.ligacoes_possiveis(frase)],
        "reducoes": [{"escrita": forma, "dita": curta} for forma, curta in voz_novas.reducoes_possiveis(frase)],
        "contracoes": contracoes_possiveis(frase),
    }


def propor(entradas):
    saida = []
    for entrada in entradas:
        feita = camada(entrada.get("frase") or "")
        saida.append({**entrada, **{campo: entrada.get(campo) or valor for campo, valor in feita.items()}})
    return saida


def conferir(entradas):
    achados = []
    for entrada in entradas:
        frase = entrada.get("frase") or ""
        achados += voz_novas.ligacao("prosodia.json", frase, entrada)
        achados += [Achado("prosodia.json", REGRA, f"'{c['cheia']}' liga como '{c['curta']}' na fala corrida, e a frase está escrita na forma cheia: {frase}") for c in contracoes_possiveis(frase)]
    return achados


def relatorio(entradas, achados):
    por_frase = {chave(e.get("frase") or "") for e in entradas}
    return [f"{len(por_frase)} frases", f"ACUSAÇÕES: {len(achados)}", *[f"  {a.onde}: [{a.regra}] {a.detalhe}" for a in achados]]


def main(argv=None):
    saida_utf8.configurar()
    analisador = argparse.ArgumentParser(prog="fala_nativa", description=USO, formatter_class=argparse.RawDescriptionHelpFormatter)
    analisador.add_argument("prosodia", help="prosodia.json da parte")
    analisador.add_argument("--propor", metavar="ARQUIVO", help="grava as entradas com a camada de fala nativa preenchida")
    argumentos = analisador.parse_args(argv)
    try:
        entradas = [e for e in voz.ler_prosodia(argumentos.prosodia, True) if isinstance(e, dict)]
    except (OSError, ValueError, SystemExit) as erro:
        sys.stderr.write(f"fala_nativa: {erro}\n")
        return 2
    if argumentos.propor:
        with open(argumentos.propor, "w", encoding="utf-8") as arquivo:
            json.dump(propor(entradas), arquivo, ensure_ascii=False, indent=1)
    achados = conferir(entradas)
    sys.stdout.write("\n".join(relatorio(entradas, achados)) + "\n")
    return 1 if achados else 0


if __name__ == "__main__":
    sys.exit(main())
