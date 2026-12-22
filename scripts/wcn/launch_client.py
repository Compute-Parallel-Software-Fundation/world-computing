"""Launch the WCN tray client without opening a console window."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
command = [ROOT / "WCN.exe", "--tray"]
kwargs = {"cwd": ROOT}
if sys.platform == "win32":
    kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW
subprocess.Popen(command, close_fds=True, **kwargs)
