from typing import Any, Literal

from pydantic import BaseModel, Field


class CadAdapterManifest(BaseModel):
    """One entry of cad/registry.json. The module registers the adapter's tools in-process;
    each tool's kind tells the gateway what it may do: "read" (query only), "create" (writes a
    new file in ~/CAD_Projects, never overwrites) or "write" (changes an open drawing/model)."""
    id: str
    display_name: str
    mode: str  # e.g. "ezdxf_and_com", "openstaad_com"
    enabled: bool = True
    executable_hint: str | None = None
    supported_outputs: list[str]
    module: str  # e.g. "cad.autocad"
    tools: dict[str, Literal["read", "create", "write"]]


class CadCommand(BaseModel):
    adapter_id: str
    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


class CadArtifactResult(BaseModel):
    adapter_id: str
    success: bool
    artifact_paths: list[str] = Field(default_factory=list)  # .dxf, .std, ...
    preview_path: str | None = None  # .svg / frame .json for CadViewport
    preview_kind: Literal["svg", "staad_frame"] | None = None
    verification: dict[str, Any] = Field(default_factory=dict)  # bbox, entity count, equilibrium
    disclaimer: str = (
        "Verify all drawings and calculations against applicable codes "
        "(IS 456 / IS 800 / IS 1893 / ACI / Eurocode) before construction use."
    )
    error: str | None = None
