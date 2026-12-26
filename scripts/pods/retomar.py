import base
import trabalho

NAO_REABRI = "o pod foi apagado antes do relatório; não reabri sozinho, para não fazer em dobro. Os commits buscados estão em refs/pods/%s/"


def sobra(tarefa, na_fila):
    if tarefa["estado"] not in ("aberta", "abrindo") or tarefa.get("worker") in na_fila:
        return tarefa
    if tarefa["estado"] == "aberta" and trabalho.relatorio_na_vps(tarefa["worker"], tarefa["desde"]):
        return dict(tarefa, estado="pronta")
    return dict(tarefa, estado="falhou", motivo=NAO_REABRI % tarefa.get("pod"))


def sobras_da_ultima_vez(pedidas):
    estado = base.ler()
    antigas = [] if base.vivos(estado) else [t for t in estado["tarefas"] if t["tarefa"] not in pedidas]
    comecadas = any(t["estado"] in ("aberta", "abrindo") for t in antigas)
    na_fila = trabalho.na_fila_do_crew() if comecadas else set()
    return [t for t in (sobra(t, na_fila) for t in antigas) if t["estado"] != "pronta"]


def contar_as_sobras(sobras):
    grupos = (("continuam na fila", ("espera", "aberta")), ("não terminaram e não reabri", ("falhou", "recusada")))
    partes = ["%s: %s" % (titulo, ", ".join(t["tarefa"] for t in sobras if t["estado"] in estados)) for titulo, estados in grupos if any(t["estado"] in estados for t in sobras)]
    if partes:
        base.avisar("tarefas da última vez que %s" % "; que ".join(partes))
