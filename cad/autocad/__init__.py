"""AutoCAD adapter: headless drawings (tools.py, ezdxf) and live drawing over COM (live.py)."""
from cad.autocad import live, tools  # noqa: F401  (registers the tools with OpenJarvis)
