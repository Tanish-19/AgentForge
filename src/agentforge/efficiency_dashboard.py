"""Build a static view over completed exploratory efficiency artifacts."""

from html import escape
import json
from os.path import relpath
from pathlib import Path
from urllib.parse import quote

PANELS = (("efficiency-validation-v1", "Efficiency evaluation", 60),
          ("efficiency-transfer-v1", "Cross-model transfer", 12))


def render(output: Path, evaluation: Path, transfer: Path, *, supplement: str = "",
           require_completed: bool = True) -> None:
    def link(path: Path) -> str:
        return escape(quote(relpath(path, output.parent), safe="/."), quote=True)

    panels = []
    for directory, (design, title, count) in zip((evaluation, transfer), PANELS):
        if not require_completed and not (directory / "analysis.json").is_file():
            continue
        data = json.loads((directory / "analysis.json").read_text())
        detail = directory / "analysis.html"
        if data["design"] != design or data["pairs"] != count or not detail.is_file():
            raise ValueError("Dashboard requires both completed registered reports")
        rows = []
        for arm, result in data["arm_metrics"].items():
            known = result["usage"]["total_tokens"]
            count_label = f"{result['successes']}/{result['count']}"
            tokens = f"{known:,}" if known is not None else f"{sum(result['usage'][k] for k in ('measured_input_subtotal','measured_output_subtotal')):,} measured"
            full = result["tokens_per_success"]
            full_label = f"{full:,.2f}" if full is not None else "Unknown"
            rows.append(f"<tr><th scope='row'>{escape(arm)}</th><td>{count_label}</td>"
                        f"<td>{tokens}</td><td>{full_label}</td><td>{result['abstentions']}</td></tr>")
        panels.append(
            f"<section><h2>{title}</h2><p><code>{escape(data['model'])}</code> · "
            f"{count} paired fixtures · {data['physical_arms']} physical executions</p>"
            "<div class='scroll'><table><thead><tr><th scope='col'>Policy</th><th scope='col'>Verified</th>"
            "<th scope='col'>Recipient tokens</th><th scope='col'>Full tokens per success</th>"
            "<th scope='col'>Abstentions</th></tr></thead><tbody>"
            + "".join(rows) + f"</tbody></table></div><a href='{link(detail)}'>Open full paired analysis</a></section>"
        )

    output.write_text(
        "<!doctype html><html lang='en'><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>AgentForge results dashboard</title><style>"
        "body{margin:0;background:#eef2f6;color:#142336;font:16px/1.5 system-ui,sans-serif}"
        "main{max-width:1000px;margin:auto;padding:2.7rem 1.1rem}h1{font-size:clamp(1.8rem,4vw,2.8rem);margin:0}"
        "h2{margin:0 0 .35rem}p{margin:.2rem 0 1.1rem}"
        "section{background:white;padding:1.4rem;border:1px solid #d6deea;border-radius:14px;margin-top:1.35rem}"
        ".scroll{overflow-x:auto}table{width:100%;border-collapse:collapse;min-width:515px}"
        "th,td{text-align:left;padding:.7rem;border-bottom:1px solid #e1e7ee}thead th{background:#f1f5fa}"
        "a{display:inline-block;color:#184b8d;font-weight:600;margin-top:1rem}"
        "summary{cursor:pointer;font-weight:600;margin:1rem 0}code{overflow-wrap:anywhere}</style>"
        "<main><h1>AgentForge results</h1><p>Exploratory matched evaluation. Independent confirmation is pending.</p>"
        + "".join(panels) + supplement + "</main></html>\n", encoding="utf-8"
    )
