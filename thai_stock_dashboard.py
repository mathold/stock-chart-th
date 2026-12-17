"""
Thai Stock 4-Panel Dashboard
============================
สร้างไฟล์ HTML กราฟ 2x2 (สี่ไทม์เฟรมของหุ้นตัวเดียว) สำหรับเปิดดูบน iPad

ไทม์เฟรม : 120 นาที / Day / Week / Month
แต่ละช่อง : แท่งเทียน + EMA 5,10,25,50,75,200 / RSI(7) / MACD(12,26,9)
เสริม     : ริบบิ้น EMA 10/30 (ribbon=True — ปุ่ม Cloud บนหน้าเว็บ)

วิธีใช้
-------
    pip install yfinance pandas plotly
    python thai_stock_dashboard.py

ไฟล์ผลลัพธ์จะถูกเซฟไว้ที่ OUTPUT_DIR แล้วเปิดจาก iPad ได้เลย
"""

from __future__ import annotations

import math
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# ─────────────────────────────────────────────────────────────
# ตั้งค่า — แก้ตรงนี้ที่เดียวพอ
# ─────────────────────────────────────────────────────────────

TICKERS = ["PTT.BK", "KBANK.BK"]      # ใส่กี่ตัวก็ได้ ได้ไฟล์ละตัว (หุ้นไทยต้องมี .BK ต่อท้าย)

BARS = 200                             # จำนวนแท่งที่แสดงต่อหนึ่งช่อง (โหมด 4 จอ)
BARS_FULL = 400                        # โหมดเต็มจอ ช่องเดียวกว้างกว่า จึงใส่ได้มากกว่า
CHART_HEIGHT = 1000                    # ความสูงรวม (px) ของไฟล์ HTML
                                       # ฝั่งเว็บ Streamlit ส่ง height=None แล้วคุมด้วย CSS ให้เต็มจอแทน
OUTPUT_DIR = os.path.expanduser("~/StockCharts")

EMA_STYLE = {                          # คาบ : (สี, ความหนาเส้น)
    5:   ("#00A651", 1.2),             # เขียว
    10:  ("#E23B3B", 1.2),             # แดง
    25:  ("#00A8E8", 1.4),             # ฟ้า
    50:  ("#E8A800", 1.4),             # เหลือง (เข้มลงนิดเพื่อให้เห็นบนพื้นขาว)
    75:  ("#FF69B4", 1.4),             # ชมพู
    200: ("#000000", 1.8),             # ดำ
}

RSI_PERIOD = 7
RSI_COLOR = "#E8A800"                  # เหลือง
RSI_LEVELS = {                         # ระดับ : สีเส้นประ
    30: "#FF69B4",                     # ชมพู
    50: "#FF8C00",                     # ส้ม
    70: "#00A651",                     # เขียว
}
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
MACD_LINE_COLOR = "#1F4EDD"            # น้ำเงิน
MACD_SIGNAL_COLOR = "#E23B3B"          # แดง

# ── ริบบิ้น (เปิด/ปิดด้วยปุ่ม Cloud บนหน้าเว็บ) ─────────────
# ระบายพื้นที่ระหว่าง EMA เร็ว/ช้า แล้วเปลี่ยนสีตามว่าเส้นไหนอยู่บน
# เขียวสด = เร็วอยู่เหนือช้า (ขาขึ้น) · ชมพูสด = เร็วอยู่ใต้ช้า (ขาลง)
RIBBON_FAST, RIBBON_SLOW = 10, 30      # เปลี่ยนคู่ได้ ไม่จำเป็นต้องมีใน EMA_STYLE
RIBBON_UP_FILL = "rgba(0,224,110,0.42)"    # เขียวสดโปร่ง
RIBBON_DOWN_FILL = "rgba(255,45,149,0.30)"  # ชมพูสดโปร่ง
RIBBON_MARK_UP = "#00B44A"             # ตัว B ตรงจุดที่ริบบิ้นเปลี่ยนเป็นเขียว
RIBBON_MARK_DOWN = "#FF2D95"           # ตัว S ตรงจุดที่ริบบิ้นเปลี่ยนเป็นชมพู
RIBBON_MARK_SIZE = 13                  # ขนาดตัวอักษร B/S

UP_COLOR, DOWN_COLOR = "#00A651", "#E23B3B"
BG_COLOR = "#FFFFFF"
GRID_COLOR = "#DCDCDC"                 # เส้นตารางเข้มขึ้นนิด อ่านระดับราคาง่ายกว่าเดิม
TEXT_COLOR = "#000000"                 # ตัวหนังสือทั้งกราฟเป็นสีดำ
AXIS_FONT_SIZE = 11                    # ตัวเลขแกนราคา (ขวามือ) — ใหญ่ขึ้นให้อ่านง่ายบน iPad
TAG_FONT_SIZE = 10.5                   # ป้ายค่าล่าสุดที่ติดขอบขวาของช่อง

TIMEFRAMES = ["120m", "Day", "Week", "Month"]   # ลำดับ: ซ้ายบน, ขวาบน, ซ้ายล่าง, ขวาล่าง

BANGKOK = ZoneInfo("Asia/Bangkok")


def now_bkk() -> datetime:
    """เวลาไทยเสมอ — เซิร์ฟเวอร์ Streamlit Cloud เป็น UTC ถ้าใช้ datetime.now()
    เฉย ๆ เวลาบนหัวกราฟจะช้าไป 7 ชั่วโมง
    """
    return datetime.now(BANGKOK)


# ─────────────────────────────────────────────────────────────
# ดึงข้อมูล
# ─────────────────────────────────────────────────────────────

def _flatten(df: pd.DataFrame) -> pd.DataFrame:
    """yfinance รุ่นใหม่คืนคอลัมน์แบบ MultiIndex — ทำให้แบนก่อน"""
    if isinstance(df.columns, pd.MultiIndex):
        df = df.droplevel(1, axis=1)
    df.columns = [str(c).title() for c in df.columns]
    # Yahoo มักแถมแท่งของวันปัจจุบันที่ยังไม่มีราคาปิดมาด้วย (Close = NaN)
    # ตัดทิ้งก่อน ไม่งั้นแท่งสุดท้ายจะว่างและตัวเลข %/อินดิเคเตอร์กลายเป็น nan
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])


def fetch_intraday(ticker: str, minutes: int = 120) -> pd.DataFrame:
    """ดึงรายชั่วโมงแล้วรวมเป็นแท่งตามที่สั่ง (ไทย 120 นาที · เมกา/คริปโต 240 นาที)

    หมายเหตุตลาดไทย: พักเที่ยง 12:30-14:30 ทำให้แท่ง 120 นาทีบางแท่ง
    กินเวลาไม่เต็ม (เช่น 12:00-12:30) — เป็นเรื่องปกติของการรวมแท่ง
    """
    import yfinance as yf

    df = yf.download(ticker, period="730d", interval="60m",
                     auto_adjust=False, progress=False)
    if df.empty:
        # หุ้นที่เพิ่งเข้า/เปลี่ยนชื่อย่อ (เช่น STECON) ขอ 730d แล้ว Yahoo คำนวณวันเริ่ม
        # เกินเพดานของตัวเองจนปฏิเสธทั้งก้อน — ขอสั้นลงแล้วได้ปกติ
        df = yf.download(ticker, period="1y", interval="60m",
                         auto_adjust=False, progress=False)
    if df.empty:
        return df
    df = _flatten(df)

    if df.index.tz is not None:
        df.index = df.index.tz_convert("Asia/Bangkok")

    return df.resample(f"{minutes}min", origin="start_day").agg({
        "Open": "first", "High": "max", "Low": "min",
        "Close": "last", "Volume": "sum",
    }).dropna(subset=["Close"])


def fetch_daily(ticker: str) -> pd.DataFrame:
    """ดึงรายวันย้อนหลังยาว ๆ ไว้ใช้ทำ Day / Week / Month"""
    import yfinance as yf

    df = yf.download(ticker, period="20y", interval="1d",
                     auto_adjust=False, progress=False)
    df = _flatten(df) if not df.empty else df
    if len(df) < 5 and is_thai_index(ticker):
        return daily_from_hourly(ticker)
    return df


def is_thai_index(ticker: str) -> bool:
    """^SET.BK · ^SET50.BK · ^SET100.BK"""
    t = ticker.upper()
    return t.startswith("^") and t.endswith(".BK")


def daily_from_hourly(ticker: str) -> pd.DataFrame:
    """แท่งวันของดัชนีไทย ประกอบจากแท่งรายชั่วโมง

    ตั้งแต่ ส.ค. 2026 Yahoo ไม่ให้แท่งวันของดัชนีไทยแล้ว (ได้แค่วันล่าสุดแท่งเดียว)
    แต่แท่ง 60 นาทียังมีย้อนหลัง ~730 วันทำการ (ราว 3 ปี) จึงรวมเอง
    ดัชนีไม่มีวอลุ่ม (เป็น 0) — DE / MCD ถอยไปคิดจากราคาล้วนอยู่แล้ว
    """
    df = fetch_intraday(ticker, 60)
    if df.empty:
        return df
    if df.index.tz is not None:
        df.index = df.index.tz_localize(None)       # ให้เหมือนแท่งวันปกติที่ไม่มีโซนเวลา
    return to_period(df, "D")


def to_period(daily: pd.DataFrame, rule: str) -> pd.DataFrame:
    return daily.resample(rule).agg({
        "Open": "first", "High": "max", "Low": "min",
        "Close": "last", "Volume": "sum",
    }).dropna(subset=["Close"])


# ─────────────────────────────────────────────────────────────
# อินดิเคเตอร์
# ─────────────────────────────────────────────────────────────

def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int) -> pd.Series:
    """RSI สูตร Wilder"""
    delta = s.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / n, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, pd.NA)
    return (100 - 100 / (1 + rs)).fillna(100)


def macd(s: pd.Series):
    line = ema(s, MACD_FAST) - ema(s, MACD_SLOW)
    signal = ema(line, MACD_SIGNAL)
    return line, signal, line - signal


def fmt(v, digits: int = 2) -> str:
    """จัดรูปตัวเลขให้อ่านง่าย เว้นว่างถ้ายังคำนวณไม่ได้"""
    try:
        if pd.isna(v):
            return "–"
    except (TypeError, ValueError):
        return "–"
    return f"{v:,.{digits}f}"


def label_axis(index: pd.DatetimeIndex, tf: str) -> list[str]:
    """ใช้ป้ายข้อความเป็นแกน X เพื่อไม่ให้เกิดช่องว่างวันหยุด/พักเที่ยง"""
    # ช่อง intraday ชื่อไม่ตายตัว (60m / 120m / 240m) เลยดูที่ตัวท้ายว่าเป็น m ไหม
    styles = {"Day": "%d/%m/%y", "Week": "%d/%m/%y", "Month": "%m/%Y",
              "Quarter": "%m/%Y", "Year": "%Y"}
    fmt = "%d/%m %H:%M" if tf.endswith("m") else styles.get(tf, "%d/%m/%y")
    return [t.strftime(fmt) for t in index]


# ─────────────────────────────────────────────────────────────
# วาดกราฟ
# ─────────────────────────────────────────────────────────────

# ตำแหน่งแถวเริ่มต้นและคอลัมน์ของแต่ละช่อง (ราคา, RSI, MACD เรียงลงมา)
PANEL_POS = [(1, 1), (1, 2), (4, 1), (4, 2)]


def readout(fig, text: str, row: int, col: int, size: int = 9.5):
    """แถบตัวเลขมุมซ้ายบนของแต่ละช่อง"""
    fig.add_annotation(
        xref="x domain", yref="y domain", x=0.006, y=0.985,
        xanchor="left", yanchor="top", align="left",
        text=text, showarrow=False, font=dict(size=size, color=TEXT_COLOR),
        bgcolor="rgba(255,255,255,0.82)", borderpad=2,
        row=row, col=col,
    )


def value_tag(fig, value, color: str, row: int, col: int, digits: int = 2,
              log: bool = False):
    """ป้ายค่าล่าสุด — ติดขอบ "ขวา" ของช่อง ทับตัวเลขแกนราคาตรงระดับนั้นพอดี

    วางนอกกรอบกราฟ จึงต้องมี margin ขวา/ระยะห่างระหว่างคอลัมน์กว้างพอ
    ไม่งั้นป้ายจะโดนตัด — ดูค่า margin(r=...) และ horizontal_spacing ข้างล่าง
    """
    if value is None or pd.isna(value):
        return
    # แกน log ของ Plotly รับตำแหน่ง annotation เป็น "เลขชี้กำลัง" ไม่ใช่ราคา
    y = float(value)
    if log:
        if y <= 0:
            return
        y = math.log10(y)
    fig.add_annotation(
        xref="x domain", yref="y", x=1.008, y=y,
        xanchor="left", yanchor="middle",
        text=f" {fmt(value, digits)} ", showarrow=False,
        font=dict(size=TAG_FONT_SIZE, color="#FFFFFF"),
        bgcolor=color, borderpad=2.5,
        row=row, col=col,
    )


def draw_ribbon(fig, df: pd.DataFrame, x: list[str], row: int, col: int,
                show_legend: bool) -> bool | None:
    """ริบบิ้น EMA เร็ว/ช้า + วงกลมตรงจุดที่เปลี่ยนสี — คืนสถานะล่าสุด (True = ขาขึ้น)

    ต้องเรียก "ก่อน" วาดแท่งเทียน เพราะ Plotly วาดตามลำดับ trace
    ถ้าเรียกทีหลังพื้นสีจะไปทับแท่งเทียน
    """
    fast, slow = df["_RIB_F"], df["_RIB_S"]
    bull = (fast >= slow).to_numpy()
    if len(bull) < 2:
        return None

    # แบ่งเป็นช่วง ๆ ตามสี แล้วระบายทีละช่วง (ต่อหัวช่วงย้อนไป 1 แท่งไม่ให้มีรอยขาด)
    breaks = [0] + [i for i in range(1, len(bull)) if bull[i] != bull[i - 1]] + [len(bull)]
    for a, b in zip(breaks[:-1], breaks[1:]):
        lo = max(a - 1, 0)
        xs = x[lo:b]
        if len(xs) < 2:
            continue
        fill = RIBBON_UP_FILL if bull[a] else RIBBON_DOWN_FILL
        fig.add_trace(go.Scatter(
            x=xs, y=slow.iloc[lo:b], mode="lines", line=dict(width=0),
            showlegend=False, hoverinfo="skip",
        ), row=row, col=col)
        fig.add_trace(go.Scatter(
            x=xs, y=fast.iloc[lo:b], mode="lines", fill="tonexty", fillcolor=fill,
            line=dict(width=0), showlegend=False, hoverinfo="skip",
        ), row=row, col=col)

    # จุดเปลี่ยนสี — B ใต้แท่ง (กลับเป็นขาขึ้น) · S เหนือแท่ง (กลับเป็นขาลง)
    flips_up = [i for i in range(1, len(bull)) if bull[i] and not bull[i - 1]]
    flips_dn = [i for i in range(1, len(bull)) if not bull[i] and bull[i - 1]]
    for idx, color, key, letter, name, pad, place in (
            (flips_up, RIBBON_MARK_UP, "Low", "B", "B = ริบบิ้นกลับเป็นขาขึ้น",
             0.995, "bottom center"),
            (flips_dn, RIBBON_MARK_DOWN, "High", "S", "S = ริบบิ้นกลับเป็นขาลง",
             1.005, "top center")):
        if not idx:
            continue
        fig.add_trace(go.Scatter(
            x=[x[i] for i in idx], y=[df[key].iloc[i] * pad for i in idx],
            mode="text", name=name,
            text=[f"<b>{letter}</b>"] * len(idx), textposition=place,
            textfont=dict(size=RIBBON_MARK_SIZE, color=color),
            # ไม่ใส่ลง legend — ตัวอย่างของ trace แบบ text ขึ้นเป็น "Aa" ไม่สื่ออะไร
            # แถมกินความกว้างแถว legend ซึ่งบน iPad มีไม่พออยู่แล้ว
            legendgroup=name, showlegend=False, hoverinfo="skip",
        ), row=row, col=col)

    return bool(bull[-1])


def draw_panel(fig, df: pd.DataFrame, tf: str, base_row: int, col: int,
               show_legend: bool, bars: int = BARS, ribbon: bool = False,
               log: bool = False):
    df = df.copy()
    for n in EMA_STYLE:
        df[f"EMA{n}"] = ema(df["Close"], n)
    df["RSI"] = rsi(df["Close"], RSI_PERIOD)
    df["MACD"], df["SIG"], df["HIST"] = macd(df["Close"])
    if ribbon:
        df["_RIB_F"] = ema(df["Close"], RIBBON_FAST)
        df["_RIB_S"] = ema(df["Close"], RIBBON_SLOW)

    df = df.tail(bars).round(4)
    x = label_axis(df.index, tf)

    # ริบบิ้นต้องมาก่อนแท่งเทียน ไม่งั้นพื้นสีทับแท่ง
    rib_bull = draw_ribbon(fig, df, x, base_row, col, show_legend) if ribbon else None

    fig.add_trace(go.Candlestick(
        x=x, open=df["Open"], high=df["High"], low=df["Low"], close=df["Close"],
        increasing_line_color=UP_COLOR, decreasing_line_color=DOWN_COLOR,
        increasing_fillcolor=UP_COLOR, decreasing_fillcolor=DOWN_COLOR,
        line_width=1, name="ราคา", legendgroup="price",
        showlegend=False, hoverinfo="x+y",
    ), row=base_row, col=col)

    for n, (color, width) in EMA_STYLE.items():
        fig.add_trace(go.Scatter(
            x=x, y=df[f"EMA{n}"], mode="lines", name=f"EMA{n}",
            line=dict(color=color, width=width),
            legendgroup=f"ema{n}", showlegend=show_legend, hoverinfo="skip",
        ), row=base_row, col=col)

    fig.add_trace(go.Bar(
        x=x, y=df["HIST"], name="MACD hist", marker_color="#D5D5D5",
        legendgroup="hist", showlegend=False, hoverinfo="skip",
    ), row=base_row + 1, col=col)
    fig.add_trace(go.Scatter(
        x=x, y=df["MACD"], mode="lines", name="MACD",
        line=dict(color=MACD_LINE_COLOR, width=1.3),
        legendgroup="macd", showlegend=show_legend,
    ), row=base_row + 1, col=col)
    fig.add_trace(go.Scatter(
        x=x, y=df["SIG"], mode="lines", name="Signal",
        line=dict(color=MACD_SIGNAL_COLOR, width=1.3),
        legendgroup="sig", showlegend=show_legend,
    ), row=base_row + 1, col=col)

    fig.add_trace(go.Scatter(
        x=x, y=df["RSI"], mode="lines", name=f"RSI{RSI_PERIOD}",
        line=dict(color=RSI_COLOR, width=1.3),
        legendgroup="rsi", showlegend=show_legend,
    ), row=base_row + 2, col=col)
    for lvl, lvl_color in RSI_LEVELS.items():
        fig.add_hline(y=lvl, line=dict(color=lvl_color, width=1, dash="dot"),
                      row=base_row + 2, col=col)

    # ── ตัวเลขล่าสุด ────────────────────────────────────────
    last = df.iloc[-1]
    prev_close = df["Close"].iloc[-2] if len(df) > 1 else last["Close"]
    bar_color = UP_COLOR if last["Close"] >= last["Open"] else DOWN_COLOR
    pct = (last["Close"] / prev_close - 1) * 100 if prev_close else 0.0

    ohlc = (f'<b>{tf}</b>   <span style="color:{bar_color}">'
            f'O {fmt(last["Open"])}   H {fmt(last["High"])}   '
            f'L {fmt(last["Low"])}   C {fmt(last["Close"])}   {pct:+.2f}%</span>')
    emas = "   ".join(
        f'<span style="color:{c}">E{n} {fmt(last[f"EMA{n}"])}</span>'
        for n, (c, _) in EMA_STYLE.items()
    )
    if rib_bull is not None:
        rib_color = RIBBON_MARK_UP if rib_bull else RIBBON_MARK_DOWN
        rib_word = "ขาขึ้น" if rib_bull else "ขาลง"
        emas += (f'   <span style="color:{rib_color}"><b>'
                 f'ริบบิ้น {RIBBON_FAST}/{RIBBON_SLOW} {rib_word}</b></span>')
    readout(fig, f"{ohlc}<br>{emas}", base_row, col)
    value_tag(fig, last["Close"], bar_color, base_row, col, log=log)

    readout(fig, f'<span style="color:{MACD_LINE_COLOR}"><b>MACD {fmt(last["MACD"], 3)}</b></span>'
                 f'   <span style="color:{MACD_SIGNAL_COLOR}"><b>SIG {fmt(last["SIG"], 3)}</b></span>',
            base_row + 1, col, size=9)

    readout(fig, f'<span style="color:{RSI_COLOR}"><b>RSI{RSI_PERIOD} '
                 f'{fmt(last["RSI"], 1)}</b></span>', base_row + 2, col, size=9)
    value_tag(fig, last["RSI"], RSI_COLOR, base_row + 2, col, digits=1)


def build_figure(ticker: str, panels: dict[str, pd.DataFrame],
                 height: int | None = CHART_HEIGHT,
                 ribbon: bool = False, log: bool = False) -> go.Figure:
    """height=None = ไม่ล็อกความสูง ปล่อยให้ยืดตามกล่องที่ครอบอยู่ (ใช้กับเว็บ)

    ribbon=True = เปิดริบบิ้น EMA (ปุ่ม Cloud บนหน้าเว็บ)
    """
    fig = make_subplots(
        rows=6, cols=2,
        row_heights=[0.21, 0.06, 0.07, 0.21, 0.06, 0.07],
        # horizontal_spacing ต้องพอสำหรับ ตัวเลขแกน + ป้ายค่าล่าสุด ของคอลัมน์ซ้าย
        vertical_spacing=0.028, horizontal_spacing=0.09,
    )

    # ไล่ตามลำดับคีย์ใน panels (ช่องแรกชื่อ 120m หรือ 240m แล้วแต่ตลาด)
    for i, (tf, df) in enumerate(panels.items()):
        if i >= len(PANEL_POS):
            break
        if df is None or df.empty:
            continue
        base_row, col = PANEL_POS[i]
        draw_panel(fig, df, tf, base_row, col, show_legend=(i == 0),
                   ribbon=ribbon, log=log)

    # ให้แกน X ของสามแถวในช่องเดียวกันเลื่อน/ซูมพร้อมกัน
    for base_row, col, anchor in ((1, 1, "x"), (1, 2, "x2"), (4, 1, "x7"), (4, 2, "x8")):
        for offset in (1, 2):
            fig.update_xaxes(matches=anchor, row=base_row + offset, col=col)
        for offset in (0, 1):
            fig.update_xaxes(showticklabels=False, row=base_row + offset, col=col)

    for base_row, col in PANEL_POS:
        fig.update_yaxes(range=[0, 100], dtick=25, row=base_row + 2, col=col)

    _style(fig, ticker, height, legend_x=0.30)
    if log:                                  # ต้องตั้งหลัง _style ไม่งั้นโดนทับ
        for base_row, col in PANEL_POS:
            fig.update_yaxes(type="log", row=base_row, col=col)
    return fig


def build_single_figure(ticker: str, df: pd.DataFrame, tf: str,
                        height: int | None = CHART_HEIGHT,
                        ribbon: bool = False, log: bool = False) -> go.Figure:
    """โหมดเต็มจอ — ไทม์เฟรมเดียว 3 แถว (ราคา / MACD / RSI) ใช้พื้นที่ทั้งหน้า"""
    fig = make_subplots(rows=3, cols=1, row_heights=[0.66, 0.14, 0.20],
                        vertical_spacing=0.022)
    draw_panel(fig, df, tf, 1, 1, show_legend=True, bars=BARS_FULL,
               ribbon=ribbon, log=log)

    for offset in (1, 2):
        fig.update_xaxes(matches="x", row=1 + offset, col=1)
    for offset in (0, 1):
        fig.update_xaxes(showticklabels=False, row=1 + offset, col=1)
    fig.update_yaxes(range=[0, 100], dtick=25, row=3, col=1)

    # เต็มจอมีที่เยอะ ขยับตัวเลขให้ใหญ่ขึ้นอีกนิด
    fig.update_xaxes(nticks=12)
    _style(fig, ticker, height, legend_x=0.24)
    fig.update_yaxes(tickfont=dict(size=AXIS_FONT_SIZE + 1.5, color=TEXT_COLOR))
    if log:
        fig.update_yaxes(type="log", row=1, col=1)
    return fig


def _style(fig: go.Figure, ticker: str, height: int | None, legend_x: float) -> None:
    """สไตล์ที่ใช้ร่วมกันทั้งโหมด 4 จอ และโหมดเต็มจอ"""
    fig.update_xaxes(type="category", nticks=7, rangeslider_visible=False,
                     showgrid=True, gridcolor=GRID_COLOR,
                     tickangle=0, tickfont=dict(size=9.5, color=TEXT_COLOR))
    # ตัวเลขแกนราคาอยู่ "ขวามือ" ทุกช่อง — ป้ายค่าล่าสุดเกาะขวาทับตัวเลขตรงระดับนั้น
    fig.update_yaxes(showgrid=True, gridcolor=GRID_COLOR,
                     tickfont=dict(size=AXIS_FONT_SIZE, color=TEXT_COLOR),
                     side="right", ticklabelposition="outside")

    fig.update_layout(
        title=dict(text=f"{ticker}  ·  {now_bkk():%d/%m/%Y %H:%M}",
                   x=0.01, font=dict(size=16, color=TEXT_COLOR)),
        height=height, autosize=True,
        paper_bgcolor=BG_COLOR, plot_bgcolor=BG_COLOR,
        font=dict(family="Arial, sans-serif", size=11, color=TEXT_COLOR),
        # ฝั่งขวาต้องกว้างพอสำหรับ ตัวเลขแกน + ป้ายค่าล่าสุด (เผื่อราคา 6 หลักแบบ BTC)
        margin=dict(l=14, r=80, t=74, b=8),
        legend=dict(orientation="h", y=1.045, x=legend_x,
                    font=dict(size=10, color=TEXT_COLOR),
                    bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified", dragmode="pan", bargap=0.1,
    )


def save(fig: go.Figure, ticker: str, out_dir: str | None = None) -> str:
    out_dir = out_dir or OUTPUT_DIR
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{ticker.replace('.', '_')}.html")
    fig.write_html(
        path, include_plotlyjs="cdn", full_html=True,
        config={"scrollZoom": True, "displaylogo": False, "responsive": True},
    )
    return path


# ─────────────────────────────────────────────────────────────

def main():
    for ticker in TICKERS:
        print(f"กำลังดึงข้อมูล {ticker} ...")
        daily = fetch_daily(ticker)
        if daily.empty:
            print(f"  ไม่พบข้อมูลของ {ticker} — ตรวจชื่อย่อดูอีกที (ต้องมี .BK)")
            continue

        panels = {
            "120m": fetch_intraday(ticker),
            "Day": daily,
            "Week": to_period(daily, "W-FRI"),
            "Month": to_period(daily, "ME"),
        }
        if panels["120m"].empty:
            print("  ไม่มีข้อมูล intraday ของตัวนี้ — ช่อง 120 นาทีจะว่าง")

        print("  เซฟไว้ที่:", save(build_figure(ticker, panels), ticker))


if __name__ == "__main__":
    main()
