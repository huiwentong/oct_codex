name = "oct_codex"
version = "0.0.1"
description = "October Culture Codex desktop launcher and shared production knowledge"
authors = ["OCT"]
tools = ["oct-codex"]
requires = ["python-3.10", "PySide6", "requests", "oct"]
cachable = False
build_command = 'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{root}/scripts/Build.ps1"'


def commands():
    env.PATH.prepend("{root}/bin")
    env.OCT_CODEX_ROOT = "{root}"
    env.OCT_CODEX_KNOWLEDGE = "{root}/Knowledge"
