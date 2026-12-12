"""Connection settings for the CORAL JupyterHub, shared by the scripts in this directory.

The hub token is read from a `.env` file and never printed. Settings, with this project's defaults:

  CORAL_ENV_FILE          path of the .env file holding CORAL_JUPYTERHUB_TOKEN
                          (default: `.env` at the root of the repository this skill lives in)
  CORAL_JUPYTERHUB_URL    hub address (default https://coral-enigma.lbl.gov/jupyterhub)
  CORAL_JUPYTERHUB_USER   hub user whose server runs the imports (default jmc)
  CORAL_RECORD_NOTEBOOK   notebook that records every action (default upload_new_data_claude.ipynb)

Needs the `websocket-client` package. In this project use
/h/jmc/src/BERIL-research-observatory/.venv-berdl/bin/python.
"""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
ENV_FILE = Path(os.environ.get("CORAL_ENV_FILE", REPO / ".env"))
URL = os.environ.get("CORAL_JUPYTERHUB_URL", "https://coral-enigma.lbl.gov/jupyterhub").rstrip("/")
USER = os.environ.get("CORAL_JUPYTERHUB_USER", "jmc")
NOTEBOOK = os.environ.get("CORAL_RECORD_NOTEBOOK", "upload_new_data_claude.ipynb")
API = f"{URL}/user/{USER}/api"
WS = API.replace("https://", "wss://").replace("http://", "ws://")


def token() -> str:
    if not ENV_FILE.exists():
        raise SystemExit(f"no .env file at {ENV_FILE}; set CORAL_ENV_FILE")
    for line in ENV_FILE.read_text().splitlines():
        if line.startswith("CORAL_JUPYTERHUB_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit(f"CORAL_JUPYTERHUB_TOKEN not found in {ENV_FILE}")


def headers() -> dict:
    return {"Authorization": f"token {token()}", "Content-Type": "application/json"}


# Text in a cell's output that means the step failed. CORAL's loaders print many failures without raising.
FAILURE = r"Error\b|EXCEPTION|Traceback|undeclared property|required property|[Cc]an ?not find|does not exist|[Ff]ailed|[Ii]nvalid "
