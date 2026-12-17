"""
ดึงรายชื่อหุ้นแยกตามกลุ่ม มาเก็บเป็น symbols.csv
=================================================

    python fetch_symbols.py                          # ลองดึงจาก SET อัตโนมัติทุกกลุ่ม
    python fetch_symbols.py รายชื่อ.xlsx --group mai  # แปลงจากไฟล์ที่โหลดมาเอง (กลุ่มเดียว)

กลุ่มที่รองรับ: SET50 · SET100 · mai · US (หุ้นเมกา) · Crypto ·
              Commodity (ทอง/น้ำมัน/สินค้าเกษตร) · Index (ดัชนีหุ้นทั่วโลก) · Bond (ตราสารหนี้)

ลำดับการทำงาน
  1. ลองเรียก API ของ SET ทีละกลุ่ม
  2. กลุ่มไหนไม่สำเร็จ ใช้รายชื่อสำรองในไฟล์นี้ (FALLBACK)

ผลลัพธ์ symbols.csv มี 5 คอลัมน์: symbol, group, name, from, until (from/until ว่าง = ไม่จำกัด)

⚠ รายชื่อสำรองด้านล่าง **ต้องตรวจสอบก่อนใช้จริง**
  SET50/SET100 ทบทวนทุก 6 เดือน (รอบ ม.ค. และ ก.ค.) · mai มีบริษัทเข้า/ออกตลอด
  วิธีอัปเดตที่แม่นที่สุด: โหลดรายชื่อจาก set.or.th มาเป็นไฟล์ Excel/CSV แล้วสั่ง
      python fetch_symbols.py ไฟล์ที่โหลดมา.xlsx --group SET50
  (กลุ่มอื่นใน symbols.csv จะถูกเก็บไว้เหมือนเดิม แก้เฉพาะกลุ่มที่ระบุ)

หมายเหตุ warrant: Yahoo Finance ไม่มีข้อมูลใบสำคัญแสดงสิทธิของไทยเลย
  (ลองแล้วทั้ง TRUE-W5.BK / TRUEW5.BK ฯลฯ ไม่มีสักแบบ) จึงไม่ใส่กลุ่ม warrant
  เพราะเลือกมาก็วาดกราฟไม่ได้
"""

from __future__ import annotations

import csv
import os
import sys

OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "symbols.csv")

# กลุ่ม -> endpoint ของ SET ที่จะลองไล่ทีละอัน
GROUPS = {
    "SET50": [
        "https://www.set.or.th/api/set/index/set50/composition?language=en",
        "https://www.set.or.th/api/set/index/SET50/composition",
    ],
    "SET100": [
        "https://www.set.or.th/api/set/index/set100/composition?language=en",
        "https://www.set.or.th/api/set/index/SET100/composition",
    ],
    "mai": [
        "https://www.set.or.th/api/set/index/mai/composition?language=en",
        "https://www.set.or.th/api/set/index/MAI/composition",
    ],
    # 4 กลุ่มนี้ไม่มี API ให้ดึง ใช้รายชื่อในสคริปต์อย่างเดียว
    # (ชื่อที่เก็บคือชื่อบน Yahoo ตรง ๆ เช่น AAPL, BTC-USD, GC=F, ^GSPC)
    "US": [],
    "Crypto": [],
    "Commodity": [],
    "Index": [],
    "Bond": [],
}

HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
    "Accept": "application/json",
    "Referer": "https://www.set.or.th/",
}

# ── รายชื่อสำรอง — แก้ได้ตามรอบทบทวนล่าสุด ──────────────────────────────
# SET50  : PDF ทางการรอบ H1/2026 + ประกาศเข้า-ออกรอบ H2/2026 และ H1/2027
# SET100 : องค์ประกอบจริงจาก SET ณ 15/12/2026 + ประกาศรอบ H1/2027
# ลิสต์รวมทั้งตัวที่กำลังจะเข้าและกำลังจะออก — ช่วงเวลาของแต่ละตัวอยู่ใน DATES ข้างล่าง

FALLBACK = {
    "SET50": """
ADVANC AOT AWC BANPU BBL BCP BDMS BEM BH BJC CBG CCET CENTEL COM7 CPALL CPF CPN
CRC DELTA EGCO GPSC GULF HMPRO IRPC IVL KBANK KCE KKP KTB KTC LH MINT MRDIYT MTC
OR OSP PTT PTTEP PTTGC RATCH SCB SCC SCGP SPRC TCAP TFG THAI TIDLOR TISCO TLI TOP
TRUE TTB TU WHA
""".split(),

    "SET100": """
AAV ADVANC AEONTS AMATA AOT AP AURA AWC BA BAM BANPU BBL BCH BCP BCPG BDMS BEM
BGRIM BH BJC BLA BTG BTS CBG CCET CENTEL CHG CK COM7 CPALL CPF CPN CRC DELTA
DOHOME EA EGCO ERW GFPT GLOBAL GPSC GST GULF GUNKUL HANA HMPRO ICHI IRPC IVL JMART
JMT KBANK KCE KKP KTB KTC LH M MBK MEGA MINT MOSHI MRDIYT MTC OR OSP PLANB PR9 PRM
PSL PTG PTT PTTEP PTTGC QH RATCH RCL SAWAD SCB SCC SCGP SIRI SPALI SPRC STA STECON
STGT STPI TASCO TCAP TFG THAI TIDLOR TISCO TLI TOA TOP TRUE TTB TTW TU VGI WHA
WHAUP
""".split(),

    # องค์ประกอบดัชนี mai จาก Investing.com (17/12/2026) จับคู่ชื่อย่อกับ Yahoo แล้ว
    # SET บล็อกการดึงอัตโนมัติ จึงยังไม่ได้เทียบกับ set.or.th โดยตรง
    "mai": """
88TH ABM ADB ADD AF AIRA AKP ALPHAX AMA AMARC APO APP ARIN ARIP ARROW ASN ASTR
ATP30 AU AUCT BC BE8 BGT BIS BKA BLESS BM BOL BPS BSM BTC BTW BVG CAZ CEYE CFARM
CHEWA CHIC CHOW CIG CLV CMO COLOUR COMAN CPANEL CPR CRD DEXON DHOUSE DIMET DOD
DPAINT EFORL EMPIRE ETE EURO FLE FLOYD FPI FSMART FVC GCAP GFC GLORY GTB GTV HANN
HARN HL HPT HYDRO I2 IDG IIG IMH IND IRCP IROYAL ITNS ITTHI IVF JAK JPARK JSP
JUBILE K KASET KCC KCM KGEN KJL KK KTMS KUMWEL KWM LDC LEO LIT LTMH LTS MAGURO
MBAX MCA MEB META MGI MGT MITSIB MMM MOONG MORE MOTHER MPJ MTW MUD NAT NCL NCP NDR
NETBAY NPK NTF NTSC NUT PACO PANEL PDG PEER PHAT PHOL PIMO PIS PLANET PLT PMC
POWER PPM PPS PRAPAT PRI PROEN PROS PSGC PTC QDC QLT QTCG QUICK READY RP RWI SAAM
SAF SALEE SANKO SCL SECURE SEI SENX SFT SGF SIMAT SK SKIN SMART SMD100 SONIC SPTX
SPVI SR SRS STC STOWER STP STX SVR SWC TAKUNI TATG TBN TERA THANA THMUI TIGER TM
TMC TMI TMILL TMW TNDT TNH TNP TPCH TPL TPLAS TPS TQR TRP TRT TRV TURTLE TVDH TVT
UBA UBIS UEC UKEM UMS UREKA VCOM VIBE VL VS WARRIX WASH WINMED WINNER XO YGG YONG
YUASA ZIGA
""".split(),

    # หุ้นเมกา — ชื่อบน Yahoo ใช้ชื่อย่อตรง ๆ ไม่ต้องเติมอะไร (ตรวจแล้ว 16/08/2026)
    "US": """
AAPL MSFT NVDA GOOGL AMZN META TSLA AVGO AMD NFLX ADBE CRM ORCL INTC QCOM CSCO
PLTR UBER COIN MSTR JPM V MA BAC WMT COST XOM JNJ PG DIS KO PEP LLY UNH BA
SPY QQQ
""".split(),

    # คริปโต — Yahoo ใช้รูปแบบ <เหรียญ>-USD (ตรวจแล้ว 16/08/2026)
    "Crypto": """
BTC-USD ETH-USD SOL-USD BNB-USD XRP-USD ADA-USD DOGE-USD AVAX-USD LINK-USD
DOT-USD LTC-USD TRX-USD SHIB-USD ATOM-USD NEAR-USD
""".split(),

    # สินค้าโภคภัณฑ์ — ราคาฟิวเจอร์ส Yahoo ใช้ลงท้าย =F (ตรวจแล้ว 16/08/2026)
    "Commodity": """
GC=F SI=F PL=F PA=F HG=F CL=F BZ=F NG=F RB=F HO=F
ZC=F ZS=F ZW=F KC=F SB=F CT=F CC=F LE=F
""".split(),

    # ดัชนีหุ้น — Yahoo ใช้ขึ้นต้น ^ (ตรวจแล้ว 16/08/2026)
    # ไม่ใส่ ^SET50.BK เพราะ Yahoo ไม่มีข้อมูล (ปุ่ม SET50 ในแอปมีทางสำรองอยู่แล้ว)
    "Index": """
^SET.BK ^GSPC ^DJI ^IXIC ^NDX ^RUT ^VIX ^N225 ^HSI ^KS11 ^TWII ^STI
000001.SS ^JKSE ^KLSE ^BSESN ^NSEI ^AXJO ^FTSE ^GDAXI ^FCHI ^STOXX50E
""".split(),

    # ตราสารหนี้ — สองแบบปนกัน อ่านคู่กันได้เลย
    #   ETF (TLT/AGG/...) = "ราคา" พันธบัตร ขึ้นเมื่อดอกเบี้ยลง
    #   ^TNX/^TYX/...     = "ผลตอบแทน" (%) วิ่งสวนทางกับราคา
    # ไทยไม่มีดัชนีพันธบัตรบน Yahoo (ThaiBMA ไม่เปิด API) จึงยังไม่มีในลิสต์
    "Bond": """
TLT IEF SHY AGG BND TIP LQD HYG BNDX BWX IGOV EMB
^TNX ^TYX ^FVX ^IRX
""".split(),
}

# ช่วงเวลาที่อยู่ในดัชนี {(กลุ่ม, ชื่อย่อ): (ตั้งแต่, ถึง)} ว่าง = ไม่จำกัด
# แอปซ่อน/โชว์ตามวันที่เอง จึงใส่รอบถัดไปล่วงหน้าได้ทันทีที่ SET ประกาศ (กลาง มิ.ย. / กลาง ธ.ค.)
# ขึ้นรอบใหม่: ลบตัวที่หมดช่วงออกจาก FALLBACK แล้วเขียน DATES ชุดใหม่แทน
_IN, _OUT = ("2027-01-01", ""), ("", "2026-12-31")
DATES = {
    **{("SET50", s): _IN for s in "CBG CENTEL IRPC KCE SPRC".split()},
    **{("SET50", s): _OUT for s in "LH MRDIYT OSP TIDLOR TLI".split()},
    **{("SET100", s): _IN for s in "MBK PSL STPI TTW".split()},
    **{("SET100", s): _OUT for s in "GFPT MOSHI QH TLI".split()},
}

# ชื่อไทยกำกับ — โชว์ในดรอปดาวน์ให้รู้ว่าตัวย่อคืออะไร (ว่าง = ใช้ตัวย่อตรง ๆ)
NAMES = {
    "GC=F": "ทองคำ", "SI=F": "เงิน", "PL=F": "แพลทินัม", "PA=F": "แพลเลเดียม",
    "HG=F": "ทองแดง", "CL=F": "น้ำมันดิบ WTI", "BZ=F": "น้ำมันดิบ Brent",
    "NG=F": "ก๊าซธรรมชาติ", "RB=F": "น้ำมันเบนซิน", "HO=F": "น้ำมันดีเซล",
    "ZC=F": "ข้าวโพด", "ZS=F": "ถั่วเหลือง", "ZW=F": "ข้าวสาลี", "KC=F": "กาแฟ",
    "SB=F": "น้ำตาล", "CT=F": "ฝ้าย", "CC=F": "โกโก้", "LE=F": "โคมีชีวิต",

    "^SET.BK": "SET ไทย", "^GSPC": "S&P 500", "^DJI": "ดาวโจนส์",
    "^IXIC": "แนสแด็ก", "^NDX": "แนสแด็ก 100", "^RUT": "รัสเซล 2000",
    "^VIX": "ดัชนีความผันผวน", "^N225": "นิกเกอิ ญี่ปุ่น", "^HSI": "ฮั่งเส็ง ฮ่องกง",
    "^KS11": "คอสปี้ เกาหลี", "^TWII": "ไต้หวัน", "^STI": "สิงคโปร์",
    "000001.SS": "เซี่ยงไฮ้", "^JKSE": "อินโดนีเซีย", "^KLSE": "มาเลเซีย",
    "^BSESN": "เซนเซ็กซ์ อินเดีย", "^NSEI": "นิฟตี้ อินเดีย", "^AXJO": "ออสเตรเลีย",
    "^FTSE": "ฟุตซี่ อังกฤษ", "^GDAXI": "แดกซ์ เยอรมนี", "^FCHI": "ฝรั่งเศส",
    "^STOXX50E": "ยูโรสต็อกซ์ 50",

    "TLT": "พันธบัตรสหรัฐ 20 ปีขึ้นไป", "IEF": "พันธบัตรสหรัฐ 7-10 ปี",
    "SHY": "พันธบัตรสหรัฐ 1-3 ปี", "AGG": "ตราสารหนี้สหรัฐรวมตลาด",
    "BND": "ตราสารหนี้สหรัฐรวมตลาด (Vanguard)", "TIP": "พันธบัตรชดเชยเงินเฟ้อ สหรัฐ",
    "LQD": "หุ้นกู้เกรดลงทุน สหรัฐ", "HYG": "หุ้นกู้ผลตอบแทนสูง สหรัฐ",
    "BNDX": "ตราสารหนี้โลก (ไม่รวมสหรัฐ)", "BWX": "พันธบัตรรัฐบาลโลก (ไม่รวมสหรัฐ)",
    "IGOV": "พันธบัตรรัฐบาลนอกสหรัฐ", "EMB": "พันธบัตรตลาดเกิดใหม่ (สกุลดอลลาร์)",
    "^TNX": "ผลตอบแทนพันธบัตรสหรัฐ 10 ปี (%)",
    "^TYX": "ผลตอบแทนพันธบัตรสหรัฐ 30 ปี (%)",
    "^FVX": "ผลตอบแทนพันธบัตรสหรัฐ 5 ปี (%)",
    "^IRX": "ผลตอบแทนตั๋วเงินคลังสหรัฐ 3 เดือน (%)",
}


def from_set_api(urls: list[str]) -> list[str]:
    try:
        import requests
    except ImportError:
        print("  ไม่ได้ติดตั้ง requests — ข้ามการดึงอัตโนมัติ")
        return []

    for url in urls:
        try:
            r = requests.get(url, headers=HEADERS, timeout=20)
            r.raise_for_status()
            data = r.json()
        except Exception as e:                              # noqa: BLE001
            print(f"    ไม่สำเร็จ: {url}  ({type(e).__name__})")
            continue

        items = (data.get("constituents") or data.get("securitySymbols")
                 or data.get("data") or data) if isinstance(data, dict) else data
        if not isinstance(items, list):
            continue

        syms = []
        for it in items:
            sym = it.get("symbol") if isinstance(it, dict) else str(it)
            if sym:
                syms.append(str(sym).strip().upper())
        if len(syms) >= 20:
            print(f"    สำเร็จ: ได้ {len(syms)} ตัว จาก {url}")
            return syms
    return []


def from_local_file(path: str) -> list[str]:
    import pandas as pd

    df = pd.read_excel(path) if path.lower().endswith((".xlsx", ".xls")) else pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    col = next((c for c in df.columns if c in ("symbol", "หลักทรัพย์", "ชื่อย่อ")), df.columns[0])
    return [str(v).strip().upper() for v in df[col] if str(v).strip() and str(v).lower() != "nan"]


def read_existing() -> dict[str, list[str]]:
    """อ่าน symbols.csv เดิม เพื่อจะได้แก้ทีละกลุ่มโดยไม่ทับกลุ่มอื่น"""
    if not os.path.exists(OUTPUT):
        return {}
    out: dict[str, list[str]] = {}
    with open(OUTPUT, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            sym = (row.get("symbol") or "").strip().upper()
            if sym:
                out.setdefault((row.get("group") or "SET100").strip(), []).append(sym)
                if (row.get("name") or "").strip():
                    NAMES.setdefault(sym, row["name"].strip())
    return out


def save(by_group: dict[str, list[str]], sources: dict[str, str]) -> None:
    order = list(GROUPS) + [g for g in by_group if g not in GROUPS]
    with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "group", "name", "from", "until"])
        for g in order:
            # ดัชนี/สินค้าโภคภัณฑ์เรียงตามลำดับที่เขียนไว้ (ตัวสำคัญขึ้นก่อน)
            syms = by_group.get(g, [])
            # ได้รายชื่อสดจาก SET/ไฟล์ผู้ใช้ = เป็นชุดปัจจุบันอยู่แล้ว ห้ามเอาช่วงเวลาเก่าไปกรองซ้ำ
            dated = sources.get(g, "") not in ("SET API", "ไฟล์ที่ผู้ใช้ให้มา")
            syms = syms if g in ("Commodity", "Index", "Bond") else sorted(set(syms))
            for s in dict.fromkeys(syms):
                w.writerow([s, g, NAMES.get(s, ""),
                            *(DATES.get((g, s), ("", "")) if dated else ("", ""))])

    print(f"\nเซฟแล้ว: {OUTPUT}")
    for g in order:
        if by_group.get(g):
            print(f"  {g:7s} {len(set(by_group[g])):3d} ตัว · ที่มา: {sources.get(g, 'ของเดิมในไฟล์')}")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    group_arg = None
    if "--group" in sys.argv:
        i = sys.argv.index("--group")
        if i + 1 < len(sys.argv):
            group_arg = sys.argv[i + 1]

    # โหมดแปลงไฟล์: แก้เฉพาะกลุ่มที่ระบุ กลุ่มอื่นคงเดิม
    if args:
        group = group_arg or "SET100"
        print(f"อ่านรายชื่อจาก {args[0]} → กลุ่ม {group}")
        by_group = read_existing() or {g: list(v) for g, v in FALLBACK.items()}
        by_group[group] = from_local_file(args[0])
        save(by_group, {group: "ไฟล์ที่ผู้ใช้ให้มา"})
        return

    by_group: dict[str, list[str]] = {}
    sources: dict[str, str] = {}
    for group, urls in GROUPS.items():
        if not urls:                       # US / Crypto / Commodity / Index / Bond — ไม่มี API
            by_group[group] = list(FALLBACK[group])
            sources[group] = "รายชื่อในสคริปต์"
            continue

        print(f"ลองดึงรายชื่อ {group} จาก SET ...")
        syms = from_set_api(urls)
        if syms:
            by_group[group], sources[group] = syms, "SET API"
            continue
        print(f"    ใช้รายชื่อสำรองแทน ({len(FALLBACK[group])} ตัว)")
        by_group[group], sources[group] = list(FALLBACK[group]), "รายชื่อสำรอง (ต้องตรวจสอบ)"

    save(by_group, sources)
    if any("สำรอง" in s for s in sources.values()):
        print("\n⚠ มีกลุ่มที่ใช้รายชื่อสำรอง อาจไม่ตรงรอบทบทวนล่าสุด")
        print("  ตรวจกับ set.or.th แล้วแก้ symbols.csv ตรง ๆ หรือสั่ง")
        print("  python fetch_symbols.py ไฟล์.xlsx --group SET50")


if __name__ == "__main__":
    main()
