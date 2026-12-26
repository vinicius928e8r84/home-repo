import sys

Fail = None
crew = None


def criar(path, branch, worktree, base):
    crew.run("worktree", ["git", "-C", path, "worktree", "add", "-b", branch, worktree, base])
    deu, texto = crew.module("freios/dependencias").ligar_ou_avisar(worktree)
    if not deu:
        sys.stderr.write("aviso: worktree sem o ESLint dos freios, o push de JavaScript vai ser recusado. %s\n" % texto)
    return crew.run("worktree", ["git", "-C", worktree, "rev-parse", "HEAD"]).strip()
