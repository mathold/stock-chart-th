"""
กราฟ 4 จอแบบชี้ช่วงเวลาเดียวกันทุกช่อง
=====================================
แตะแท่งในช่องไหน อีก 3 ช่องจะระบายแถบที่ช่วงเวลาเดียวกัน ถ้าช่วงนั้นอยู่นอก
200 แท่งที่แสดงอยู่ ช่องนั้นจะเลื่อนไปหาเอง

st.plotly_chart ทำแบบนี้ไม่ได้ (สั่งให้ช่องอื่นเลื่อนตามไม่ได้) จึงวาดใน
component ของเราเอง — ฝั่งเบราว์เซอร์อยู่ที่ sync_chart/index.html

ลำดับการทำงาน
    แตะ → ช่วงอยู่ในแท่งที่โหลดมาแล้ว  = เบราว์เซอร์ขีดเองทันที
        → อยู่นอก = ส่ง {s, e, shift} กลับมา → take_click() จำไว้ → window() ตัดข้อมูลใหม่
"""

from __future__ import annotations

import os
import shutil
import tempfile

import pandas as pd
import streamlit as st

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = "sync4"

# แท่ง intraday เก็บเป็นเวลาไทย แต่แท่งวันเป็น "วันของตลาดนั้น" ต้องแปลงก่อนจับคู่
# ไม่งั้นแท่งตี 1 ของหุ้นเมกาจะไปตกวันถัดไป · ไม่อยู่ในนี้ = นิวยอร์ก
MARKET_TZ = {
    "^N225": "Asia/Tokyo", "^KS11": "Asia/Seoul", "^HSI": "Asia/Hong_Kong",
    "^TWII": "Asia/Taipei", "^STI": "Asia/Singapore", "000001.SS": "Asia/Shanghai",
    "^JKSE": "Asia/Jakarta", "^KLSE": "Asia/Kuala_Lumpur", "^BSESN": "Asia/Kolkata",
    "^NSEI": "Asia/Kolkata", "^AXJO": "Australia/Sydney", "^FTSE": "Europe/London",
    "^GDAXI": "Europe/Berlin", "^FCHI": "Europe/Paris", "^STOXX50E": "Europe/Berlin",
}


def market_tz(ticker: str) -> str:
    t = ticker.upper()
    if t.endswith(".BK"):
        return "Asia/Bangkok"
    if t.endswith("-USD"):
        return "UTC"
    return MARKET_TZ.get(t, "America/New_York")


def spans(index: pd.DatetimeIndex, tf: str, ticker: str):
    """(เวลาเริ่ม, เวลาจบ) ของแต่ละแท่ง ตามเวลาของตลาดนั้น (ไม่มีโซนเวลา)"""
    if tf.endswith("m"):
        s = index
        if s.tz is not None:
            s = s.tz_convert(market_tz(ticker)).tz_localize(None)
            if ticker.upper().endswith("=F"):   # ฟิวเจอร์เริ่มวันใหม่ 18:00 นิวยอร์ก
                s = s + pd.Timedelta(hours=7)   # 7 ไม่ใช่ 6 เพราะแท่งรวมเริ่มก่อนเปิดได้ 1 ชม.
                s = s + pd.to_timedelta((s.dayofweek == 6).astype(int), unit="D")
        return s, s + pd.Timedelta(minutes=int(tf[:-1]))
    if index.tz is not None:
        index = index.tz_localize(None)
    day = index.normalize()
    end = day + pd.Timedelta(days=1)
    if tf == "Week":                        # ป้ายของ W-FRI คือวันศุกร์ปลายสัปดาห์
        return end - pd.Timedelta(days=7), end
    if tf == "Month":                       # ป้ายของ ME คือวันสิ้นเดือน
        return day.to_period("M").start_time, end
    return day, end


def _ms(idx: pd.DatetimeIndex) -> list[int]:
    return [int(v) for v in idx.as_unit("ms").asi8]


def take_click(symbol: str) -> dict[str, tuple[int, int]]:
    """อ่านจุดที่เพิ่งแตะ คืน {ไทม์เฟรม: (เริ่ม, จบ)} ของช่องที่ต้องเลื่อนย้อนหลัง"""
    ss = st.session_state
    if ss.get("_sync_symbol") != symbol:
        ss._sync_symbol, ss._sync_at = symbol, {}
    v = ss.get(KEY)
    if isinstance(v, dict) and v.get("nonce") != ss.get("_sync_nonce"):
        ss._sync_nonce = v.get("nonce")
        if v.get("symbol") == symbol:
            if v.get("reset"):
                ss._sync_at = {}
            else:
                at = {tf: (int(v["s"]), int(v["e"])) for tf in v.get("shift", [])}
                ss._sync_at = {**ss._sync_at, **at}
    return ss._sync_at


def window(df: pd.DataFrame, tf: str, ticker: str, at: tuple[int, int] | None,
           bars: int) -> pd.DataFrame:
    """ตัดท้ายข้อมูลให้ช่วงที่แตะอยู่กลางจอ (ตัวช่วยวาดจะ tail(bars) ต่อเอง)

    อินดิเคเตอร์ทุกตัวมองย้อนหลังอย่างเดียว ตัดท้ายออกแล้วค่าเดิมไม่เปลี่ยน
    """
    if at is None or df is None or len(df) <= bars:
        return df
    s, e = spans(df.index, tf, ticker)
    lo, hi = pd.Timestamp(at[0], unit="ms"), pd.Timestamp(at[1], unit="ms")
    hit = ((s < hi) & (e > lo)).nonzero()[0]
    if not len(hit):
        return df
    mid = (int(hit[0]) + int(hit[-1])) // 2
    return df.iloc[:min(len(df), max(mid + bars // 2, bars))]


def panel_meta(full: pd.DataFrame, shown: pd.DataFrame, tf: str, ticker: str,
               pos: int, bars: int, labels: list[str]) -> dict:
    """ข้อมูลที่ฝั่งเบราว์เซอร์ใช้จับคู่แท่งข้ามช่อง"""
    cut = shown.tail(bars)
    s, e = spans(cut.index, tf, ticker)
    fs, fe = spans(full.index, tf, ticker)
    nice = "%d/%m/%y %H:%M" if tf.endswith("m") else "%m/%Y" if tf == "Month" else "%d/%m/%y"
    return {"tf": tf, "axis": (1, 2, 7, 8)[pos], "x": labels,
            "lab": [t.strftime(nice) for t in cut.index],
            "s": _ms(s), "e": _ms(e), **{k[0].lower(): [float(v) for v in cut[k]] for k in ("Open", "High", "Low", "Close")},
            "min": _ms(fs[:1])[0], "max": _ms(fe[-1:])[0],
            "shifted": len(shown) < len(full)}


@st.cache_resource(show_spinner=False)
def _component(stamp: float):
    """เสิร์ฟ index.html คู่กับ plotly.min.js ที่มากับไลบรารี (สำรองตอนต่อ CDN ไม่ได้)"""
    import plotly
    import streamlit.components.v1 as components
    folder = tempfile.mkdtemp(prefix="sync_chart_")
    shutil.copy(os.path.join(HERE, "sync_chart", "index.html"), folder)
    shutil.copy(os.path.join(os.path.dirname(plotly.__file__), "package_data",
                             "plotly.min.js"), folder)
    return components.declare_component("sync_chart", path=folder)


def show(fig, symbol: str, panels: list[dict]) -> None:
    from plotly.offline import get_plotlyjs_version
    page = os.path.join(HERE, "sync_chart", "index.html")
    _component(os.path.getmtime(page))(
        fig=fig.to_json(), panels=panels, symbol=symbol,
        version=get_plotlyjs_version(), key=KEY, default=None)
