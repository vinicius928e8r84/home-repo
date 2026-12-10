import os

Fail = None
crew = None

WINDOWS = os.name == "nt"
PASSO = "migrar-estado"
AJUDA = ("with the watcher stopped, move state/crew to state/time and leave state/crew as a link to it (a junction on Windows), "
         "so the Pi extensions loaded with the old path keep writing to the right place; run it once on each machine with the state (home-repo#168)")


def ja_trocado(velho, novo):
    return os.path.lexists(velho) and os.path.lexists(novo) and os.path.realpath(velho) == os.path.realpath(novo)


def vigia_rodando(velho):
    with open(os.path.join(velho, "watch.lock"), "a+b") as trava:
        return not crew.module("time_fila").tentar_travar(trava)


def ligar(velho, novo):
    if WINDOWS:
        crew.run(PASSO, ["cmd", "/c", "mklink", "/J", velho, novo])
    else:
        os.symlink(os.path.basename(novo), velho, target_is_directory=True)


def mover(velho, novo):
    try:
        os.rename(velho, novo)
    except OSError as e:
        raise Fail(PASSO, "não deu para mover %s para %s: %s" % (crew.posix(velho), crew.posix(novo), e)) from None
    try:
        ligar(velho, novo)
    except (Fail, OSError):
        os.rename(novo, velho)
        raise


def trocar(estado):
    velho, novo = os.path.join(estado, "crew"), os.path.join(estado, "time")
    if ja_trocado(velho, novo):
        return dict(ok=True, trocado=False, nota="já trocado: %s é o link para %s" % (crew.posix(velho), crew.posix(novo)))
    if os.path.lexists(novo) and os.path.lexists(velho):
        raise Fail(PASSO, "state/time (%s) já existe ao lado de um state/crew de verdade: junte as duas à mão e rode de novo" % crew.posix(novo))
    if os.path.lexists(novo):
        return dict(ok=True, trocado=False, nota="já trocado: %s está no lugar e não há state/crew" % crew.posix(novo))
    if not os.path.isdir(velho):
        return dict(ok=True, trocado=False, nota="não há %s nesta máquina: nada a trocar" % crew.posix(velho))
    if vigia_rodando(velho):
        raise Fail(PASSO, "o vigia está rodando (segura %s): pare-o e rode de novo" % crew.posix(os.path.join(velho, "watch.lock")))
    mover(velho, novo)
    return dict(ok=True, trocado=True, estado=crew.posix(novo), link=crew.posix(velho))


def registrar(sub):
    s = sub.add_parser(PASSO, help=AJUDA)
    s.set_defaults(fn=lambda a: trocar(os.path.join(crew.ROOT, "state")))
