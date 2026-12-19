import importlib

from cad import adapters
from core.tools import (  # noqa: F401  (registers the tools with OpenJarvis)
    calendar_add,
    cards,
    cloud,
    day_review,
    deep_research,
    download_document,
    eng_calc,
    file_ops,
    file_search,
    mail,
    memory_tools,
    morning_brief,
    open_app,
    read_page,
    reminders,
    routines,
    save_pdf,
    screen,
    system,
    weather,
    whiteboard,
    windows,
)

for _adapter in adapters():  # each enabled CAD adapter registers its own tools
    importlib.import_module(_adapter.module)
