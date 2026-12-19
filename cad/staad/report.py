"""Calc report of the open STAAD.Pro model (PRD FR-19): an A4 PDF in ~/CAD_Projects with the
model, loads, reactions, member forces, a deflection check and the equilibrium check. HTML is
printed to PDF by Edge's engine (ships with Windows), so nothing extra is installed.

It reports analysis results and checks only; it does not design or size reinforcement."""
import html
import json
import subprocess
import tempfile
import winreg
from datetime import date
from pathlib import Path
from typing import Any

from openjarvis.core.registry import ToolRegistry
from openjarvis.core.types import ToolResult
from openjarvis.tools._stubs import BaseTool, ToolSpec

from cad.autocad.tools import free_path
from cad.staad.tools import CONCRETE_KN_M3, E_M25, NU, STATUS, member_forces, sidecar, with_staad

SPAN_LIMIT = 250  # IS 456 cl. 23.2 (a): span / 250
FOOTER = "Prepared with Alfred from STAAD.Pro output: to be checked by the engineer."


def report_data(staad, case: int | None = None) -> dict:
    """Everything the report shows, read from the open, analysed model."""
    load, out, geo = staad.Load, staad.Output, staad.Geometry
    primaries = list(load.GetPrimaryLoadCaseNumbers() or [])
    combos = list(load.GetLoadCombinationCaseNumbers() or [])
    case = case or (combos[0] if combos else primaries[-1])
    supports = list(staad.Support.GetSupportNodes() or [])
    cases = {c: load.GetLoadCaseTitle(c) for c in primaries + combos}
    members = member_forces(staad, case)
    for r in members:  # service sag of beams: primary cases added (unfactored), relative to the ends
        if r["kind"] == "beam":
            # the distance argument is metres from the start (not a fraction); results in metres
            at = [r["length_m"] * i / 10 for i in range(11)]
            sag = [sum(out.GetIntermediateMemberTransDisplacements(r["member"], x, c)[1] for c in primaries)
                   for x in at]
            r["service_sag_mm"] = round(max(abs(v) for v in sag) * 1000, 2)
    model = staad.GetSTAADFile()
    frame = json.loads(sidecar(model).read_text(encoding="utf-8")) if sidecar(model).exists() else {}
    status = staad.GetAnalysisStatus() or {}
    return {
        "model": model, "case": case, "cases": cases, "primaries": primaries,
        "nodes": {n: [round(v, 3) for v in geo.GetNodeCoordinates(n)] for n in geo.GetNodeList()},
        "supports": supports, "members": members,
        "reactions": {c: {n: [round(v, 2) for v in out.GetSupportReactions(n, c)] for n in supports}
                      for c in cases},
        "expected_kn": frame.get("expected", {}),
        "status": STATUS.get(status.get("ReturnValue"), str(status.get("ReturnString", "unknown"))),
        "warnings": list(staad.GetAnalysisWarningMessages() or []),
        "errors": list(staad.GetAnalysisErrorMessages() or []),
    }


def frame_svg(nodes: dict, members: list[dict], supports: list) -> str:
    """Elevation of the frame (X-Y), members labelled, supports as triangles."""
    xs, ys = [v[0] for v in nodes.values()], [v[1] for v in nodes.values()]
    w, h = max(xs) - min(xs) or 1, max(ys) - min(ys) or 1
    s = min(560 / w, 300 / h)
    P = lambda n: (40 + (nodes[n][0] - min(xs)) * s, 330 - (nodes[n][1] - min(ys)) * s)
    parts = []
    for r in members:
        (x1, y1), (x2, y2) = P(r["nodes"][0]), P(r["nodes"][1])
        parts.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" class="m"/>'
                     f'<text x="{(x1 + x2) / 2 + 4:.1f}" y="{(y1 + y2) / 2 - 4:.1f}">{r["member"]}</text>')
    for n in supports:
        x, y = P(n)
        parts.append(f'<path d="M{x:.1f} {y:.1f} l-8 12 h16 z" class="s"/>')
    return (f'<svg viewBox="0 0 640 360" class="frame">{"".join(parts)}</svg>')


def table(head: list[str], rows: list[list[Any]]) -> str:
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table>"


def checks(d: dict) -> tuple[list[list], list[list]]:
    """(deflection rows, equilibrium rows), each ending in OK / EXCEEDS / CHECK."""
    defl = []
    for r in d["members"]:
        if "service_sag_mm" in r:
            limit = r["length_m"] * 1000 / SPAN_LIMIT
            defl.append([r["member"], r["length_m"], r["service_sag_mm"], round(limit, 1),
                         "OK" if r["service_sag_mm"] <= limit else "EXCEEDS"])
    eq = []
    for c, title in d["cases"].items():
        total = round(sum(v[1] for v in d["reactions"][c].values()), 2)
        applied = d["expected_kn"].get(str(c))
        if applied is None:
            eq.append([c, title, total, "-", "applied load not known (model not built by Alfred)"])
        else:
            gap = abs(total - applied) / max(abs(applied), 1e-9) * 100
            eq.append([c, title, total, applied, "OK" if gap <= 0.5 else f"CHECK ({gap:.1f} % apart)"])
    return defl, eq


CSS = """@page { size: A4; margin: 16mm 14mm 18mm;
  @bottom-center { content: "FOOTER  ·  page " counter(page) " of " counter(pages); font: 8pt Segoe UI, Arial; color: #555; } }
body { font: 9.5pt/1.4 Segoe UI, Arial, sans-serif; color: #111; }
h1 { font-size: 16pt; margin: 0 0 2mm; } h2 { font-size: 11.5pt; margin: 6mm 0 2mm; border-bottom: 1px solid #999; }
table { border-collapse: collapse; width: 100%; margin: 1mm 0 3mm; page-break-inside: auto; }
th, td { border: 1px solid #bbb; padding: 1mm 1.6mm; text-align: right; } th { background: #eee; }
td:first-child, th:first-child { text-align: left; } tr { page-break-inside: avoid; }
.frame { width: 100%; height: 70mm; } .frame .m { stroke: #111; stroke-width: 2.2; }
.frame .s { fill: none; stroke: #111; } .frame text { font-size: 9px; fill: #555; }
.meta td { text-align: left; border: none; padding: 0.4mm 2mm 0.4mm 0; }
.note { color: #444; font-size: 8.5pt; } .bad { color: #b00; font-weight: 600; }""".replace("FOOTER", FOOTER)


def report_html(d: dict) -> str:
    defl, eq = checks(d)
    name = Path(d["model"]).stem
    members = d["members"]
    sections = sorted({(r["kind"], r["b_mm"], r["d_mm"]) for r in members})
    fmt = lambda pair: f"{pair[0]} / {pair[1]}"
    worst = [r for r in defl if r[-1] != "OK"] + [r for r in eq if r[-1].startswith("CHECK")]
    unchecked = " Equilibrium not checked: the applied load isn't known." if any(r[3] == "-" for r in eq) else ""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>{html.escape(name)} calc report</title>
<style>{CSS}</style></head><body>
<h1>Structural analysis report: {html.escape(name)}</h1>
<table class="meta">
<tr><td>Model</td><td>{html.escape(d["model"])}</td></tr>
<tr><td>Date</td><td>{date.today():%d %b %Y}</td></tr>
<tr><td>Analysis</td><td>{html.escape(d["status"])}, {len(d["warnings"])} warnings, {len(d["errors"])} errors</td></tr>
<tr><td>Units</td><td>kN, m (sections and deflections in mm). Moments kN m.</td></tr>
<tr><td>Sign convention</td><td>STAAD local axes: axial + tension, MZ about local z; reactions in global axes, FY + upward.</td></tr>
</table>
<p class="{'bad' if worst else 'note'}">{("Checks needing attention: " + str(len(worst)) if worst else "All checks below passed.") + unchecked}</p>

<h2>1. Geometry</h2>
{frame_svg(d["nodes"], members, d["supports"])}
{table(["Node", "X", "Y", "Z", "Support"], [[n, *xyz, "yes" if n in d["supports"] else ""] for n, xyz in d["nodes"].items()])}
{table(["Member", "Type", "Nodes", "Length (m)", "b x d (mm)"], [[r["member"], r["kind"], f"{r['nodes'][0]}-{r['nodes'][1]}", r["length_m"], f"{r['b_mm']} x {r['d_mm']}"] for r in members])}

<h2>2. Materials and sections</h2>
<p>Concrete M25 to IS 456: E = {E_M25 / 1e6:.0f} GPa (5000 √fck), ν = {NU}, density {CONCRETE_KN_M3:g} kN/m³.</p>
{table(["Used for", "b (mm)", "d (mm)"], [list(s) for s in sections])}

<h2>3. Load cases</h2>
{table(["Case", "Title", "Type"], [[c, t, "primary" if c in d["primaries"] else "combination"] for c, t in d["cases"].items()])}

<h2>4. Support reactions</h2>
{"".join(f"<p><b>Case {c}: {html.escape(t)}</b></p>" + table(["Node", "FX", "FY", "FZ", "MX", "MY", "MZ"], [[n, *v] for n, v in d["reactions"][c].items()]) for c, t in d["cases"].items())}

<h2>5. Member forces, case {d["case"]}: {html.escape(d["cases"].get(d["case"], ""))}</h2>
{table(["Member", "Type", "Axial min / max (kN)", "Shear min / max (kN)", "Moment min / max (kN m)", "at (m)"], [[r["member"], r["kind"], fmt(r["axial_kn"]), fmt(r["shear_kn"]), fmt(r["moment_knm"]), fmt(r["moment_at_m"])] for r in members])}

<h2>6. Checks</h2>
<p><b>Beam deflection, span/{SPAN_LIMIT} (IS 456 cl. 23.2 a).</b></p>
{table(["Member", "Span (m)", "Service sag (mm)", "Limit (mm)", "Result"], defl) if defl else "<p>No beams.</p>"}
<p class="note">Short-term elastic sag under the unfactored primary cases added together, at mid-span, relative to the
member ends. IS 456's limit applies to the final deflection including creep and shrinkage, so treat a pass here
as indicative only.</p>
<p><b>Equilibrium: sum of vertical reactions against the applied load.</b></p>
{table(["Case", "Title", "Σ FY (kN)", "Applied (kN)", "Result"], eq)}
<p><b>Analysis messages.</b></p>
{"".join(f"<p class='note'>{html.escape(m)}</p>" for m in d["errors"] + d["warnings"]) or "<p class='note'>None.</p>"}
</body></html>"""


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    edge = winreg.QueryValue(winreg.HKEY_LOCAL_MACHINE,
                             r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe")
    with tempfile.TemporaryDirectory() as profile:  # its own profile: never touches the user's Edge
        subprocess.run([edge, "--headless", "--edge-skip-compat-layer-relaunch", "--disable-gpu", "--no-pdf-header-footer",
                        f"--user-data-dir={profile}", f"--print-to-pdf={pdf_path}",
                        html_path.as_uri()], check=True, timeout=90, capture_output=True)
    if not pdf_path.exists():
        raise RuntimeError("Edge did not write the PDF")


@ToolRegistry.register("staad_calc_report")
class CalcReportTool(BaseTool):
    is_local = True

    @property
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name="staad_calc_report",
            description=("After analysis: write an A4 PDF calc report of the open STAAD.Pro model "
                         "into CAD_Projects (geometry, sections, load cases, reactions, member "
                         "forces, a span/250 deflection check and the equilibrium check). Results "
                         "and checks only: it does not design reinforcement."),
            parameters={"type": "object", "properties": {
                "load_case": {"type": "integer",
                              "description": "Case for the member force table (default: the first combination)."}}},
            category="cad", timeout_seconds=240)

    def execute(self, **p: Any) -> ToolResult:
        def build(staad):
            d = report_data(staad, int(p["load_case"]) if p.get("load_case") else None)
            pdf = free_path(f"{Path(d['model']).stem}-calc", (".pdf", ".html"))
            page = pdf.with_suffix(".html")
            page.write_text(report_html(d), encoding="utf-8")
            print_pdf(page, pdf)
            defl, eq = checks(d)
            return {"pdf": str(pdf), "html": str(page), "members": len(d["members"]),
                    "deflection": [r for r in defl if r[-1] != "OK"] or "all beams OK",
                    "equilibrium": eq}
        return with_staad("staad_calc_report", build)
