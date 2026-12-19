import os
import sys

from scripts.video.cli import main
from scripts.video.conferir import vigia

if __name__ == "__main__":
    argv = sys.argv[1:]
    if argv[:1] == ["conferir"] and not os.environ.get(vigia.ENV):
        sys.exit(vigia.vigiar(argv))
    sys.exit(main(argv))
