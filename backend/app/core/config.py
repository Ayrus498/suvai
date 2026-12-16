"""Runtime configuration (env-overridable)."""
import os
from pathlib import Path

from . import legacy

legacy.adopt_env()                                   # ZEUS_* variables of the old name are read as SUVAI_*

DATA_DIR = Path(os.environ.get("SUVAI_DATA_DIR", Path.home() / ".local" / "share" / "suvai"))
# Chats that have no project folder yet live in this app-owned folder; it is never shown as a project.
legacy.move_tool_folders(DATA_DIR, Path.home() / ".suvai" if "SUVAI_HOME" not in os.environ else None)
SCRATCH_DIR = Path(os.environ.get("SUVAI_SCRATCH_DIR", DATA_DIR / "no-folder"))
# The first time such a chat needs files, they are saved in its own folder under here, `<WORKSPACE_DIR>/chat-<id>/src` (see api/routes/live.py), and the chat says where.
# The user can move the chat to a folder of their own with the folder button under the prompt box.
WORKSPACE_DIR = Path(os.environ.get("SUVAI_WORKSPACE_DIR", DATA_DIR / "workspace"))


def chat_workspace(session_id: int) -> Path:
    """Where the files of a chat with no folder are saved."""
    return WORKSPACE_DIR / f"chat-{session_id}" / "src"
DB_PATH = Path(os.environ.get("SUVAI_DB", DATA_DIR / "suvai.db"))
DEFAULT_OLLAMA = os.environ.get("SUVAI_OLLAMA_URL", "http://localhost:11434")
HOST = os.environ.get("SUVAI_HOST", "127.0.0.1")
PORT = int(os.environ.get("SUVAI_PORT", "8765"))
MAX_AGENT_STEPS = int(os.environ.get("SUVAI_MAX_STEPS", "40"))
COMMAND_TIMEOUT = int(os.environ.get("SUVAI_CMD_TIMEOUT", "120"))
MAX_FILE_BYTES = 1_000_000
MAX_OUTPUT_CHARS = 20_000

VERSION = "0.2.1"
FOUNDER = "Ayrus498"
GITHUB_URL = "https://github.com/Ayrus498/suvai"
WEBSITE_URL = "https://suvai-agent.web.app/"
LICENSE_NAME = "MIT"
