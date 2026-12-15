"""One-page HTML sign-off sheet for the reviewer."""

from __future__ import annotations

from html import escape
from pathlib import Path
from string import Template

from audit_kit.runner import AuditRun, summarize

_PAGE = Template("""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>AI Output Audit Sign-off</title>
<style>
  body { font: 12px/1.4 system-ui, -apple-system, "Segoe UI", sans-serif; color: #1a1a1a; background: #fff;
         max-width: 900px; margin: 24px auto; padding: 0 16px; }
  h1 { font-size: 18px; margin: 0 0 4px; }
  h2 { font-size: 13px; margin: 18px 0 6px; text-transform: uppercase; letter-spacing: .04em; color: #444; }
  .meta { color: #555; margin: 0; }
  table { width: 100%; border-collapse: collapse; }
  th, td { border: 1px solid #ccc; padding: 4px 6px; text-align: left; vertical-align: top; }
  th { background: #f3f3f3; }
  td.num { text-align: right; font-variant-numeric: tabular-nums; }
  .FAIL, .NOT_TESTED { color: #a40000; font-weight: 600; }
  .clean { color: #2d6a2d; }
  .disposition { width: 22%; }
  .signoff td { height: 28px; }
  .signoff th { width: 22%; }
  code { font-size: 11px; word-break: break-all; }
  @media print { body { margin: 0; max-width: none; } }
</style>
</head>
<body>
<h1>AI Output Audit &mdash; Sign-off Sheet</h1>
<p class="meta">Run <code>$run_id</code> &middot; prepared $generated_at by ai-output-audit-kit v$version (automated)</p>
<p class="meta">Outputs: <code>$outputs_path</code> &middot; SHA-256 <code>$outputs_sha</code></p>
<p class="meta">Rules: <code>$rules_path</code> &middot; SHA-256 <code>$rules_sha</code> &middot; sampling seed $seed</p>

<h2>Results by control</h2>
<table>
<tr><th>Check</th><th>Control</th><th>Pass</th><th>Fail</th><th>Not tested</th></tr>
$summary_rows
</table>
<p class="meta">$records records tested &middot; $with_exceptions with at least one exception &middot; $selected selected for review</p>

<h2>Items selected for human review</h2>
<table>
<tr><th>Record</th><th>Why selected</th><th>Exceptions found</th><th class="disposition">Reviewer disposition</th></tr>
$sample_rows
</table>

<h2>Sign-off</h2>
<table class="signoff">
<tr><th>Reviewed by</th><td>$reviewer</td></tr>
<tr><th>Review date</th><td></td></tr>
<tr><th>Conclusion</th><td>&#9744; Accept &nbsp; &#9744; Accept with exceptions noted &nbsp; &#9744; Reject &mdash; rework required</td></tr>
<tr><th>Signature</th><td></td></tr>
</table>
</body>
</html>
""")


def _summary_rows(run: AuditRun) -> str:
    rows = []
    for check_id, counts in summarize(run)["checks"].items():
        rows.append(
            f"<tr><td>{check_id}</td><td>{escape(counts['name'])}</td><td class=num>{counts['PASS']}</td>"
            f"<td class=num>{counts['FAIL']}</td><td class=num>{counts['NOT_TESTED']}</td></tr>"
        )
    return "\n".join(rows)


def _sample_rows(run: AuditRun) -> str:
    rows = []
    for record_id, reason in run.sample.items():
        found = run.exceptions_for(record_id)
        exceptions = "<br>".join(
            f'<span class="{r.status.value}">{r.check_id} {r.status.value}</span>: {escape(r.detail)}' for r in found
        ) or '<span class="clean">none (random sample of passing items)</span>'
        rows.append(f"<tr><td>{escape(record_id)}</td><td>{escape(reason)}</td><td>{exceptions}</td><td></td></tr>")
    return "\n".join(rows)


def write_signoff(run: AuditRun, metadata: dict, out_dir: Path) -> Path:
    summary = summarize(run)
    inputs = metadata["inputs"]
    html = _PAGE.substitute(
        run_id=escape(metadata["run_id"]),
        generated_at=escape(metadata["generated_at_utc"]),
        version=escape(metadata["tool_version"]),
        outputs_path=escape(inputs["outputs"]["path"]),
        outputs_sha=inputs["outputs"]["sha256"],
        rules_path=escape(inputs["rules"]["path"]),
        rules_sha=inputs["rules"]["sha256"],
        seed=metadata["sampling_seed"],
        summary_rows=_summary_rows(run),
        records=summary["records"],
        with_exceptions=summary["records_with_exceptions"],
        selected=summary["selected_for_review"],
        sample_rows=_sample_rows(run),
        reviewer=escape(metadata["reviewer"]),
    )
    path = out_dir / "signoff.html"
    out_dir.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path
