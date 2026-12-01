"""API keys for Axel's tools, read from the environment or a gitignored .env. Values are never printed.

Search order: the environment, film/.env, then AXEL_ENV_FILES (colon-separated), then the .env files of sibling
projects on this machine that already hold the keys. Nothing is copied out of those files.
"""
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
HOME = pathlib.Path.home()
FALLBACK = [HOME / "dev/MBPrep/mbprep/.env", HOME / "dev/godlogic/.env", HOME / "dev/mb3/mb3prepbot/.env",
            HOME / "dev/agents/hal-meetings/.env.local"]


def env_files():
    extra = [pathlib.Path(p) for p in os.environ.get("AXEL_ENV_FILES", "").split(":") if p]
    return [ROOT / ".env", *extra, *FALLBACK]


def find(name):
    """The key's value, or '' when no file holds it."""
    if os.environ.get(name):
        return os.environ[name]
    for env in env_files():
        if env.exists():
            for line in env.read_text().splitlines():
                if line.startswith(f"{name}="):
                    v = line.split("=", 1)[1].split("#")[0].strip().strip("\"'")
                    if v:
                        return v
    return ""


def need(name):
    v = find(name)
    if not v:
        raise SystemExit(f"{name} is not set (environment, film/.env, AXEL_ENV_FILES)")
    return v
