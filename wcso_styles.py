"""Page styling and small HTML building blocks."""
from pathlib import Path

import html

import streamlit as st

from wcso_config import COLORS, PRIORITY_COLORS

CSS = f"""
<style>
[data-testid="stAppViewContainer"] {{ background: {COLORS['bg']}; }}
.block-container {{ padding-top: 1.2rem; max-width: 1500px; }}
.wcso-header {{ background:#fff; border:1px solid {COLORS['line']}; border-radius:12px; padding:16px 22px;
               display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:12px;
               margin-bottom:18px; }}
.wcso-title {{ font-size:1.45rem; font-weight:700; color:{COLORS['ink']}; margin:0; letter-spacing:-0.01em; }}
.wcso-sub {{ font-size:0.86rem; color:{COLORS['muted']}; margin-top:2px; }}
.pill {{ display:inline-block; padding:3px 10px; border-radius:999px; font-size:0.75rem; font-weight:600;
         margin-left:6px; }}
.pill-ok {{ background:{COLORS['green_light']}; color:{COLORS['green_dark']}; }}
.pill-wait {{ background:#fff4e0; color:#7a4b00; }}
.pill-off {{ background:#eceff1; color:#455a64; }}
.step {{ display:flex; align-items:center; gap:10px; font-weight:600; color:{COLORS['ink']};
         margin:-2px 0 6px 0; font-size:0.98rem; }}
.step .num {{ background:{COLORS['green']}; color:#fff; border-radius:50%; width:26px; height:26px;
              display:inline-flex; align-items:center; justify-content:center; font-size:0.8rem; }}
.step .spacer {{ flex:1; }}
.infobox {{ background:{COLORS['bg']}; border:1px solid {COLORS['line']}; border-radius:8px; padding:9px 12px;
            font-size:0.82rem; line-height:1.5; }}
.infobox b {{ color:{COLORS['ink']}; }}
.ok-text {{ color:#1f6b3f; font-weight:600; }}
.reco {{ background:#e8f1fb; border:1px solid #b9d3ee; border-radius:8px; padding:9px 12px;
         font-size:0.82rem; color:#173a5e; line-height:1.45; }}
.kpi {{ background:#fff; border:1px solid {COLORS['line']}; border-top:4px solid transparent; border-radius:10px;
        padding:10px 14px; height:86px; box-sizing:border-box; overflow:hidden; }}
.kpi .lbl {{ font-size:0.78rem; color:{COLORS['muted']}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.kpi .val {{ font-size:1.6rem; font-weight:700; color:{COLORS['ink']}; line-height:1.2; margin-top:4px;
             white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }}
.runline {{ font-size:0.8rem; color:{COLORS['muted']}; margin:6px 0 10px 0; }}
.legend {{ font-size:0.8rem; line-height:1.9; }}
.legend span.sw {{ display:inline-block; width:12px; height:12px; border-radius:3px; margin-right:7px;
                   vertical-align:middle; }}
.empty {{ background:#fff; border:1px dashed #9fb3a7; border-radius:10px; padding:16px 18px;
          font-size:0.9rem; color:{COLORS['muted']}; margin-bottom:12px; }}
.empty b {{ color:{COLORS['ink']}; }}
.example-badge {{ background:#fff4e0; color:#7a4b00; font-size:0.75rem; font-weight:600; padding:3px 10px;
                  border-radius:999px; }}
</style>
"""


THEME_FILE = Path(__file__).with_name("wcso_theme.css")


def _theme_css() -> str:
    """Theme rules from wcso_theme.css (green buttons, pills, tabs, sliders...)."""
    try:
        return "<style>\n" + THEME_FILE.read_text(encoding="utf-8") + "\n</style>"
    except OSError:
        return ""


def inject_css():
    st.markdown(_theme_css() + CSS, unsafe_allow_html=True)


def header(ee_status: str = "off"):
    pill = {"ok": ('pill-ok', 'Earth Engine connected'),
            "off": ('pill-off', 'Earth Engine: not connected yet'),
            "error": ('pill-wait', 'Earth Engine: sign-in failed')}[ee_status]
    st.markdown(
        f"""<div class="wcso-header">
        <div><div class="wcso-title">Wetland Change Screening Observatory</div>
        <div class="wcso-sub">Satellite screening of open mires for follow-up by IR aerial-photo interpretation
        and fieldwork · pilot counties in Sweden</div></div>
        <div><span class="pill {pill[0]}">{pill[1]}</span><span class="pill pill-wait">Change analysis: in development</span></div>
        </div>""",
        unsafe_allow_html=True,
    )


def step(num: int, title: str, status: str | None = None):
    pill = ""
    if status == "ready":
        pill = '<span class="pill pill-ok">Ready</span>'
    elif status == "wait":
        pill = '<span class="pill pill-wait">Needed</span>'
    elif status == "preview":
        pill = '<span class="pill pill-wait">Preview</span>'
    st.markdown(f'<div class="step"><span class="num">{num}</span>{title}<span class="spacer"></span>{pill}</div>',
                unsafe_allow_html=True)


def kpi(label: str, value: str, color: str | None = None):
    top = f"border-top-color:{color};" if color else ""
    tip = html.escape(f"{label}: {value}", quote=True)
    st.markdown(f'<div class="kpi" style="{top}" title="{tip}"><div class="lbl">{html.escape(label)}</div>'
                f'<div class="val">{html.escape(value)}</div></div>', unsafe_allow_html=True)


def priority_legend():
    rows = "".join(f'<div><span class="sw" style="background:{c}"></span>{k}</div>' for k, c in PRIORITY_COLORS.items())
    st.markdown(f'<div class="legend"><b>Follow-up priority</b>{rows}</div>', unsafe_allow_html=True)
