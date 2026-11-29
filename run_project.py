"""Start or test this folder. The logic is shared in tools/devkit (same for every folder).

uv run python run_project.py              start everything, Ctrl+C stops it
uv run python run_project.py test         tests + typecheck + boot/browser smoke
uv run python run_project.py test --fast  tests + typecheck only
"""

import sys
from pathlib import Path

here = Path(__file__).resolve().parent
root = next((p for p in (here, *here.parents) if (p / "tools" / "devkit").is_dir()), None)
if root is None:
    sys.exit("Can't find tools/devkit above this folder - keep it inside the project folder.")
sys.path.insert(0, str(root / "tools"))
from devkit import main  # noqa: E402

main(__file__)
