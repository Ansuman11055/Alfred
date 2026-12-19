"""open_app: launch one of a few known desktop apps. Permission checks live in the gateway;
this tool only knows how to find and start the four apps, never an arbitrary executable."""
import glob
import os
import subprocess
import winreg
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

# Fallback install locations when the App Paths registry key is missing.
KNOWN_APPS: dict[str, list[str]] = {
    "chrome.exe": [r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
                   r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"],
    "brave.exe": [r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
                  r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\Application\brave.exe"],
    "code.exe": [r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe",
                 r"%ProgramFiles%\Microsoft VS Code\Code.exe"],
    # Versioned folders: wildcards, newest version wins.
    "acad.exe": [r"%ProgramFiles%\Autodesk\AutoCAD *\acad.exe"],
    "staadpro.exe": [r"%ProgramFiles%\Bentley\Engineering\STAAD.Pro *\STAAD\Bentley.Staad.exe"],
}


def resolve_exe(app: str) -> Path | None:
    app = app.lower()
    if app not in KNOWN_APPS:
        return None
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{app}"
            with winreg.OpenKey(hive, key) as k:
                exe = Path(os.path.expandvars(winreg.QueryValue(k, None).strip('"')))
                if exe.is_file():
                    return exe
        except OSError:
            pass
    for cand in KNOWN_APPS[app]:
        for exe in sorted(glob.glob(os.path.expandvars(cand)), reverse=True):
            return Path(exe)
    return None


BROWSERS = ("brave.exe", "chrome.exe")


def browser() -> str:
    """The user's browser for Alfred (alfred.toml [apps] browser); "" = Windows' default."""
    from shared.vault import settings
    return str(settings().get("apps", {}).get("browser", "")).lower()


def open_url(url: str) -> None:
    """Open a web page in the user's browser for Alfred, else in Windows' default browser."""
    import webbrowser
    exe = resolve_exe(browser()) if browser() else None
    if exe:
        subprocess.Popen([str(exe), url], close_fds=True, creationflags=subprocess.DETACHED_PROCESS)
    else:
        webbrowser.open_new_tab(url)


@ToolRegistry.register("open_app")
class OpenAppTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="open_app",
            description=("Open a desktop application on the user's PC. Allowed apps: "
                         f"{browser() or 'chrome.exe'} (the user's web browser, optionally with an http(s) URL; "
                         "use it for anything on the web unless the user names another browser), "
                         "brave.exe / chrome.exe (browsers by name), Code.exe (VS Code, optionally with a "
                         "file or folder path), acad.exe (AutoCAD), StaadPro.exe (STAAD.Pro)."),
            parameters={
                "type": "object",
                "properties": {
                    "app": {"type": "string",
                            "enum": ["brave.exe", "chrome.exe", "Code.exe", "acad.exe", "StaadPro.exe"]},
                    "target": {"type": "string",
                               "description": "Optional URL (browsers) or absolute path to open."},
                },
                "required": ["app"],
            },
            category="desktop",
        )

    def execute(self, **params: Any) -> ToolResult:
        app = str(params.get("app", ""))
        exe = resolve_exe(app)
        if exe is None:
            return ToolResult(tool_name="open_app", success=False,
                              content=f"{app} is not installed or not a known app.")
        args = [str(exe)] + ([str(params["target"])] if params.get("target") else [])
        subprocess.Popen(args, shell=False, close_fds=True,
                         creationflags=subprocess.DETACHED_PROCESS)
        return ToolResult(tool_name="open_app", content=f"Opened {app}.")
