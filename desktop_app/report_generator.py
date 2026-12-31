"""
Sınav Haftası — Dinamik Günlük ve Final Rapor Üreticisi (.json ve .html)
Herhangi bir gün sayısı ve blok sayısına otomatik uyum sağlar.
"""
from __future__ import annotations

import html
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from config import REPORTS_DIR, THEME_COLORS
from database import CampDatabase


def get_report_paths_for_profile(db: CampDatabase) -> tuple[Path, Path]:
    prof = db.get_camp_profile()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    slug = f"camp_report_{prof.start_date.isoformat()}_to_{prof.end_date.isoformat()}"
    return REPORTS_DIR / f"{slug}.json", REPORTS_DIR / f"{slug}.html"


def build_daily_summary(db: CampDatabase, camp_date: str) -> dict[str, Any]:
    day_blocks = db.get_day_blocks(camp_date)
    subjects = db.get_subject_breakdown(camp_date)
    violations = db.get_violations(camp_date=camp_date, limit=200)

    completed = sum(1 for b in day_blocks if b["status"] == "COMPLETED")
    warnings = sum(1 for b in day_blocks if b["status"] == "WARNING")
    failed = sum(1 for b in day_blocks if b["status"] == "VIOLATION")
    focused_sec = sum(int(b["focused_seconds"]) for b in day_blocks)
    target_sec = sum(int(b["target_seconds"]) for b in day_blocks) or 1

    return {
        "camp_date": camp_date,
        "completed_blocks": completed,
        "warning_blocks": warnings,
        "violation_blocks": failed,
        "total_blocks": len(day_blocks),
        "focused_seconds": focused_sec,
        "focused_hours": round(focused_sec / 3600.0, 2),
        "target_hours": round(target_sec / 3600.0, 2),
        "completion_rate_pct": min(100.0, round((focused_sec / target_sec) * 100.0, 1)),
        "subjects": subjects,
        "violation_count": len(violations),
        "violations": violations,
    }


def generate_final_camp_reports(
    db: CampDatabase,
    json_path: Path | None = None,
    html_path: Path | None = None,
) -> dict[str, Any]:
    prof = db.get_camp_profile()
    def_json, def_html = get_report_paths_for_profile(db)
    j_target = json_path or def_json
    h_target = html_path or def_html

    progress = db.get_camp_progress_summary()
    all_blocks = db.get_all_blocks()
    subjects = db.get_subject_breakdown(camp_date=None)
    violations = db.get_violations(camp_date=None, limit=1000)

    days_map: dict[str, list[dict[str, Any]]] = {}
    max_cols = 1
    for b in all_blocks:
        days_map.setdefault(b["camp_date"], []).append(b)
    for blist in days_map.values():
        max_cols = max(max_cols, len(blist))

    report_data: dict[str, Any] = {
        "project": prof.camp_name,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "camp_period": {
            "start": prof.camp_start_dt.isoformat(timespec="seconds"),
            "end": prof.camp_end_dt.isoformat(timespec="seconds"),
            "total_days": prof.total_days,
            "focus_minutes": prof.focus_minutes,
            "break_minutes": prof.break_minutes,
        },
        "summary": {
            **progress,
            "remaining_jokers": db.get_remaining_jokers(),
            "total_jokers": prof.total_jokers,
            "total_violations": len(violations),
        },
        "subject_distribution": subjects,
        "block_matrix": all_blocks,
        "violations": violations,
        "json_path": str(j_target),
        "html_path": str(h_target),
    }

    j_target.parent.mkdir(parents=True, exist_ok=True)
    h_target.parent.mkdir(parents=True, exist_ok=True)
    j_target.write_text(json.dumps(report_data, ensure_ascii=False, indent=2), encoding="utf-8")
    h_target.write_text(_render_report_html(report_data, days_map, max_cols), encoding="utf-8")
    return report_data


def _render_report_html(
    report: dict[str, Any],
    days_map: dict[str, list[dict[str, Any]]],
    max_cols: int,
) -> str:
    c = THEME_COLORS
    s = report["summary"]
    p = report["camp_period"]
    camp_title = html.escape(report["project"])

    matrix_rows_html = []
    for d_str in sorted(days_map.keys()):
        blocks = sorted(days_map[d_str], key=lambda x: x["block_index"])
        day_num = blocks[0]["day_number"] if blocks else 1
        cells = []
        for b in blocks:
            st = b["status"]
            if st == "COMPLETED":
                bg, st_label = c["emerald"], "Tamamlandı"
            elif st == "WARNING":
                bg, st_label = c["amber"], "Uyarı / Joker"
            elif st == "VIOLATION":
                bg, st_label = c["crimson"], "İhlal / Eksik"
            else:
                bg, st_label = "#20232B", "Beklemede"
            mins = int(round(b["focused_seconds"] / 60))
            t_mins = int(round(b["target_seconds"] / 60))
            tip = html.escape(
                f"Gün {day_num} ({d_str}) • Blok {b['block_index']} ({b['scheduled_start']}-{b['scheduled_end']}) | "
                f"Ders: {b['subject_name']} | Süre: {mins}/{t_mins} dk | Durum: {st_label}"
            )
            subj_short = html.escape(str(b["subject_name"])[:14])
            cells.append(
                f'<div class="cell" style="background:{bg}" title="{tip}">'
                f'<span class="b-idx">B{b["block_index"]}</span>'
                f'<span class="b-sub">{subj_short}</span>'
                f'<span class="b-min">{mins}/{t_mins}dk</span>'
                f"</div>"
            )
        matrix_rows_html.append(
            f'<div class="day-row">'
            f'<div class="day-label">Gün {day_num}<small>{d_str}</small></div>'
            f'<div class="day-cells" style="grid-template-columns: repeat({max_cols}, minmax(68px, 1fr));">{"".join(cells)}</div>'
            f"</div>"
        )

    max_subj_sec = max((x["seconds"] for x in report["subject_distribution"]), default=1) or 1
    subj_rows = []
    for item in report["subject_distribution"]:
        pct = min(100.0, round((item["seconds"] / max_subj_sec) * 100.0, 1))
        subj_rows.append(
            f'<div class="subj-row">'
            f'<div class="subj-head"><span>{html.escape(item["subject"])}</span>'
            f'<span>{item["hours"]} saat ({item["minutes"]} dk)</span></div>'
            f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%"></div></div>'
            f"</div>"
        )
    if not subj_rows:
        subj_rows.append('<p class="muted">Kayıtlı ders süresi bulunmuyor.</p>')

    viol_rows = [
        f"<tr><td>{html.escape(v['timestamp'])}</td><td>{html.escape(v['source'])}</td>"
        f"<td>{html.escape(v['category'])}</td><td>{html.escape(v['detail'])}</td></tr>"
        for v in report["violations"][:60]
    ]
    viol_table_body = "".join(viol_rows) or '<tr><td colspan="4" class="muted">Hiç ihlal kaydedilmedi — Kusursuz disiplin!</td></tr>'

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{camp_title} — Final Özet Raporu</title>
<style>
  :root {{
    --bg: {c["bg_main"]}; --card: {c["bg_card"]}; --border: {c["border"]};
    --text: {c["text_primary"]}; --muted: {c["text_secondary"]};
    --emerald: {c["emerald"]}; --crimson: {c["crimson"]}; --amber: {c["amber"]};
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 32px; background: var(--bg); color: var(--text); font-family: 'Segoe UI', Inter, system-ui, sans-serif; }}
  .container {{ max-width: 1160px; margin: 0 auto; }}
  .header, .panel {{ background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 22px 26px; margin-bottom: 20px; }}
  h1 {{ margin: 0 0 6px 0; font-size: 24px; }}
  h2 {{ margin: 0 0 16px 0; font-size: 18px; }}
  .muted {{ color: var(--muted); font-size: 13px; }}
  .stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 20px; }}
  .stat-card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; }}
  .stat-val {{ font-size: 28px; font-weight: 700; margin-top: 6px; }}
  .progress-outer {{ height: 14px; background: #0D0E11; border: 1px solid var(--border); border-radius: 7px; overflow: hidden; margin-top: 12px; }}
  .progress-inner {{ height: 100%; background: var(--emerald); }}
  .day-row {{ display: flex; align-items: center; gap: 14px; margin-bottom: 10px; overflow-x: auto; }}
  .day-label {{ width: 115px; flex-shrink: 0; font-weight: 600; font-size: 13px; }}
  .day-label small {{ display: block; color: var(--muted); font-weight: 400; }}
  .day-cells {{ flex: 1; display: grid; gap: 8px; }}
  .cell {{ border: 1px solid var(--border); border-radius: 7px; padding: 8px 6px; text-align: center; min-height: 60px; display: flex; flex-direction: column; justify-content: center; gap: 2px; }}
  .b-idx {{ font-size: 11px; font-weight: 700; opacity: 0.9; }}
  .b-sub {{ font-size: 11px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .b-min {{ font-size: 10px; opacity: 0.8; }}
  .subj-row {{ margin-bottom: 12px; }}
  .subj-head {{ display: flex; justify-content: space-between; font-size: 13px; margin-bottom: 5px; }}
  .bar-track {{ height: 10px; background: #0D0E11; border-radius: 5px; overflow: hidden; border: 1px solid var(--border); }}
  .bar-fill {{ height: 100%; background: var(--emerald); }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--border); }}
  th {{ color: var(--muted); font-weight: 600; }}
</style>
</head>
<body>
<div class="container">
  <div class="header">
    <h1>{camp_title} — Final Özet Raporu</h1>
    <div class="muted">Dönem: {html.escape(p["start"])} → {html.escape(p["end"])} ({p["total_days"]} Gün • {p["focus_minutes"]} dk Odak / {p["break_minutes"]} dk Mola)</div>
    <div class="progress-outer"><div class="progress-inner" style="width:{s["percentage"]}%"></div></div>
    <div class="muted" style="margin-top:8px;">İlerleme: <strong>%{s["percentage"]}</strong> — <strong>{s["focused_hours"]} / {s["target_hours"]} Saat</strong></div>
  </div>
  <div class="stats-grid">
    <div class="stat-card"><div class="muted">Tamamlanan Blok</div><div class="stat-val" style="color:var(--emerald)">{s["completed_blocks"]} / {s["total_blocks"]}</div></div>
    <div class="stat-card"><div class="muted">Toplam Odak</div><div class="stat-val">{s["focused_hours"]} Saat</div></div>
    <div class="stat-card"><div class="muted">Uyarı / Jokerli Blok</div><div class="stat-val" style="color:var(--amber)">{s["warning_blocks"]}</div></div>
    <div class="stat-card"><div class="muted">Toplam İhlal</div><div class="stat-val" style="color:var(--crimson)">{s["total_violations"]}</div></div>
  </div>
  <div class="panel"><h2>Blok Matrisi</h2>{"".join(matrix_rows_html)}</div>
  <div class="panel"><h2>Ders Dağılımı</h2>{"".join(subj_rows)}</div>
  <div class="panel"><h2>İhlal Kayıtları</h2><table><thead><tr><th>Zaman</th><th>Kaynak</th><th>Kategori</th><th>Detay</th></tr></thead><tbody>{viol_table_body}</tbody></table></div>
</div>
</body>
</html>"""
