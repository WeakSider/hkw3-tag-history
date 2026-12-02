"""
build_tag_history.py
--------------------
Turns the engineering-database export "AD_Histórico cambios TAG" (columns: Tabla, Id, LastTag, OldTags)
into a searchable Excel workbook + a JSON file for the tag-history website.

Usage:
    python build_tag_history.py historic_tags.xlsx Tag_History.xlsx [--json tag_history.json]

Assumption (checked against the data, see How_to_use sheet):
    OldTags is listed NEWEST -> OLDEST, separated by " , ".
    The first old tag is the name used immediately before LastTag.
"""
import argparse
import json
import re
import string
from collections import defaultdict
from datetime import date

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.utils.indexed_list import IndexedList
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.table import Table, TableStyleInfo

SEP = " , "
MIN_PREV_COLS = 9
SEARCH_SLOTS = 50
BULK_ROWS = 500

TABLE_INFO = {
    "IC_DCS": "DCS I/O channel",
    "IC_CABLE": "I&C cable",
    "EL_CABLE": "Electrical cable",
    "EL_RACEWAY": "Electrical raceway (tray/conduit)",
    "PR_LISTA_LINEAS": "Process line (line list)",
    "PR_VALV_ONOFF": "On/off valve",
    "IC_SIGNAL": "I&C signal",
    "IC_JB": "Junction box",
    "IC_INST": "Instrument",
    "EL_OTHER_LOAD": "Electrical load (other)",
    "EL_EQUIPMNT": "Electrical equipment",
    "EL_EQUIP_ELEC": "Electrical equipment (elec. data)",
    "ME_LISTA_EQUIPOS": "Mechanical equipment (equipment list)",
    "PR_DATOS_INSTRUMENTOS": "Instrument process data",
    "EL_REEL": "Electrical cable drum",
    "IC_CABLCODE": "I&C cable type code",
    "EL_JUMPER": "Electrical jumper",
    "PR_VALV_CONTROL": "Control valve",
    "IC_RACEWAY": "I&C raceway",
    "IC_JB_TYPE": "Junction box type",
    "EL_CABLCODE": "Electrical cable type code",
    "IC_TIPICOS_DWG": "I&C typical drawing",
    "IC_MATERIALES": "I&C material",
    "PR_MISCELANEOS": "Process misc. item",
    "PR_DATOS_FOSOS": "Pit / sump data",
    "PR_VALV_PSV": "Safety valve (PSV)",
    "IC_RWAYCODE": "I&C raceway type code",
    "IC_CABLE_GLAND": "Cable gland",
    "IC_REEL": "I&C cable drum",
}
DISCIPLINE = {"EL": "Electrical", "IC": "I&C", "PR": "Process", "ME": "Mechanical"}

_UP = str.maketrans(string.ascii_lowercase, string.ascii_uppercase)


def clean(tag) -> str:
    """Display form: tabs / non-breaking spaces -> space, trimmed."""
    return re.sub(r"[\t\xa0]+", " ", str(tag)).strip()


def key(tag) -> str:
    """Search key: drop spaces, tabs, '-', '_' and upper-case (ASCII only, same as Excel UPPER)."""
    return re.sub(r"[\s\-_]", "", str(tag)).translate(_UP)


# Excel equivalent of key() for a cell reference
def xl_key(ref: str) -> str:
    return (f'UPPER(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM({ref}),'
            f'CHAR(9),""),CHAR(160),"")," ",""),"-",""),"_",""))')


def table_type(t):
    return TABLE_INFO.get(t, t)


def discipline(t):
    return DISCIPLINE.get(str(t).split("_")[0], "Other")


# ----------------------------------------------------------------------------------------------
# 1. Read + model
# ----------------------------------------------------------------------------------------------
def load(path):
    df = pd.read_excel(path, dtype=str).fillna("")
    need = {"Tabla", "Id", "LastTag", "OldTags"}
    missing = need - set(df.columns)
    if missing:
        raise SystemExit(f"Missing columns in export: {missing}")
    objs = []
    for r in df.itertuples(index=False):
        latest = clean(r.LastTag)
        olds = [clean(x) for x in str(r.OldTags).split(SEP) if x.strip()]  # newest -> oldest
        objs.append({"id": r.Id.strip(), "table": r.Tabla.strip(), "latest": latest, "olds": olds})
    return objs


def analyse(objs):
    by_id = {o["id"]: o for o in objs}
    cur_ids = defaultdict(set)   # key -> ids where it is the latest name
    all_ids = defaultdict(set)   # key -> ids that used it at any time
    for o in objs:
        o["lkey"] = key(o["latest"])
        o["keys"] = [o["lkey"]] + [key(x) for x in o["olds"]]
        cur_ids[o["lkey"]].add(o["id"])
        for k in o["keys"]:
            all_ids[k].add(o["id"])

    # per-object reuse warning (same table only = real mix-up risk)
    for o in objs:
        notes = []
        earlier = sorted(i for i in all_ids[o["lkey"]] - {o["id"]}
                         if by_id[i]["table"] == o["table"] and o["lkey"] not in (by_id[i]["lkey"],))
        if earlier:
            notes.append("Current name was earlier used by: " +
                         ", ".join(f'{i} (now {by_id[i]["latest"]})' for i in earlier[:3]) +
                         (" ..." if len(earlier) > 3 else ""))
        taken = []
        for k, raw in zip(o["keys"][1:], o["olds"]):
            for i in sorted(cur_ids[k] - {o["id"]}):
                if by_id[i]["table"] == o["table"]:
                    taken.append(f"{raw} is now {i}")
        taken = list(dict.fromkeys(taken))
        if taken:
            notes.append("Old name now used by another object: " + "; ".join(taken[:3]) +
                         (" ..." if len(taken) > 3 else ""))
        o["warn"] = " | ".join(notes)

    # reused keys (>1 object)
    reused = []
    for k, ids in all_ids.items():
        if len(ids) < 2:
            continue
        cur = sorted(cur_ids[k])
        old = sorted(ids - set(cur))
        tables = {by_id[i]["table"] for i in ids}
        if cur and old:
            same = any(by_id[c]["table"] == by_id[x]["table"] for c in cur for x in old)
            cat = ("1 Old name of one object = current name of another (same table)" if same else
                   "2 Old name of one object = current name of another (different tables)")
        elif len(cur) > 1:
            cat = "4 Same current tag in different tables"
        else:
            same = len({by_id[i]["table"] for i in old}) < len(old)
            cat = ("3 Old name used by several objects (same table)" if same else
                   "5 Old name used by several objects (different tables)")
        # tag text as written (latest spelling if current somewhere)
        raw = None
        for i in cur:
            raw = by_id[i]["latest"]
        if raw is None:
            o = by_id[old[0]]
            raw = o["olds"][o["keys"][1:].index(k)]
        reused.append({
            "key": k, "tag": raw, "cat": cat, "n": len(ids),
            "cur": "; ".join(f'{i} ({by_id[i]["table"]})' for i in cur),
            "old": "; ".join(f'{i} ({by_id[i]["table"]}) -> now {by_id[i]["latest"]}' for i in old),
            "tables": ", ".join(sorted(tables)),
        })
    reused.sort(key=lambda r: (r["cat"], r["key"]))
    return all_ids, cur_ids, reused


# ----------------------------------------------------------------------------------------------
# 2. Workbook
# ----------------------------------------------------------------------------------------------
ARIAL = "Arial"
F_HDR = Font(name=ARIAL, bold=True, color="FFFFFF")
FILL_HDR = PatternFill("solid", fgColor="1F4E78")
FILL_HELP_HDR = PatternFill("solid", fgColor="808080")
FILL_INPUT = PatternFill("solid", fgColor="FFFF00")
FILL_LATEST = PatternFill("solid", fgColor="C6EFCE")
FILL_LATEST_HIT = PatternFill("solid", fgColor="00B050")
FILL_OLD_HIT = PatternFill("solid", fgColor="FFD966")
F_GREY = Font(name=ARIAL, color="808080", size=9)
F_BLUE = Font(name=ARIAL, color="0000FF")
THIN = Side(style="thin", color="BFBFBF")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)


def header(ws, row, headers, helper_from=None):
    for c, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=c, value=h)
        cell.font = F_HDR
        cell.fill = FILL_HELP_HDR if helper_from and c >= helper_from else FILL_HDR
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def add_table(ws, name, ref, style="TableStyleLight9"):
    t = Table(displayName=name, ref=ref)
    t.tableStyleInfo = TableStyleInfo(name=style, showRowStripes=True)
    ws.add_table(t)


def widths(ws, w):
    for col, width in w.items():
        ws.column_dimensions[col].width = width


def build(objs, all_ids, cur_ids, reused, src_name, out):
    by_id = {o["id"]: o for o in objs}
    n_prev = max(MIN_PREV_COLS, max(len(o["olds"]) for o in objs))
    N = len(objs)

    wb = Workbook()
    wb._fonts = IndexedList([Font(name=ARIAL, size=10, family=2)])  # default font for all cells

    ws_s = wb.active
    ws_s.title = "Search"
    ws_b = wb.create_sheet("Bulk_Convert")
    ws_o = wb.create_sheet("Objects")
    ws_t = wb.create_sheet("Tag_Index")
    ws_r = wb.create_sheet("Reused_Names")
    ws_m = wb.create_sheet("Summary")
    ws_h = wb.create_sheet("How_to_use")

    # ---------------- Objects (one row per object) ----------------
    prev_hdr = [f"Previous {i}" + (" (most recent)" if i == 1 else "") for i in range(1, n_prev + 1)]
    o_hdr = (["Object Id", "Table", "Discipline", "Object type", "Latest tag", "No. of old names",
              "Original tag (first known)"] + prev_hdr +
             ["Full history (oldest -> latest)", "Reuse warning (same table)",
              "Latest key", "All keys", "Search hit", "Hit no."])
    col = {h: i + 1 for i, h in enumerate(o_hdr)}
    L = {h: get_column_letter(i) for h, i in col.items()}
    header(ws_o, 1, o_hdr, helper_from=col["Latest key"])
    objs_sorted = sorted(objs, key=lambda o: (o["table"], o["latest"]))
    for r, o in enumerate(objs_sorted, 2):
        chain = o["olds"][::-1] + [o["latest"]]
        row = [o["id"], o["table"], discipline(o["table"]), table_type(o["table"]), o["latest"],
               len(o["olds"]), chain[0]] + o["olds"] + [None] * (n_prev - len(o["olds"]))
        row += [" -> ".join(chain), o["warn"] or None, o["lkey"], "|" + "|".join(o["keys"]) + "|"]
        for c, v in enumerate(row, 1):
            ws_o.cell(row=r, column=c, value=v)
        ws_o.cell(row=r, column=col["Search hit"],
                  value=f'=IF(Search!$C$8="",0,IF(ISNUMBER(FIND(Search!$C$8,{L["All keys"]}{r})),1,0))')
        ws_o.cell(row=r, column=col["Hit no."],
                  value=f'=N({L["Hit no."]}{r-1})+{L["Search hit"]}{r}')
    last_o = N + 1
    add_table(ws_o, "tblObjects", f"A1:{get_column_letter(len(o_hdr))}{last_o}")
    ws_o.freeze_panes = "F2"
    widths(ws_o, {"A": 11, "B": 16, "C": 11, "D": 24, "E": 26, "F": 9, "G": 26})
    for h in prev_hdr:
        ws_o.column_dimensions[L[h]].width = 24
    ws_o.column_dimensions[L["Full history (oldest -> latest)"]].width = 70
    ws_o.column_dimensions[L["Reuse warning (same table)"]].width = 50
    ws_o.column_dimensions[L["Latest key"]].width = 18
    ws_o.column_dimensions[L["All keys"]].width = 30
    for c in ("Latest tag",):
        for r in range(2, last_o + 1):
            ws_o.cell(row=r, column=col[c]).font = Font(name=ARIAL, bold=True, color="006100")
    ws_o.cell(row=1, column=col["Latest key"]).comment = Comment(
        "Helper columns (grey): used by the Search sheet. Don't edit.", "Tag tool")

    def oref(h):
        return f"Objects!${L[h]}$2:${L[h]}${last_o}"

    # ---------------- Tag_Index (one row per tag version) ----------------
    t_hdr = ["Tag", "Tag key", "Status", "Version no. (1 = first known)", "Versions behind latest",
             "Object Id", "Table", "Object type", "Latest tag", "Objects using this name", "Reuse note"]
    rows = []
    for o in objs:
        n = len(o["olds"])
        rows.append([o["latest"], o["lkey"], "LATEST", n + 1, 0, o["id"], o["table"],
                     table_type(o["table"]), o["latest"]])
        for i, t in enumerate(o["olds"]):
            rows.append([t, key(t), "OLD", n - i, i + 1, o["id"], o["table"],
                         table_type(o["table"]), o["latest"]])
    for rw in rows:
        k, oid, status = rw[1], rw[5], rw[2]
        rw.append(len(all_ids[k]))
        note = None
        if status == "OLD":
            others = [i for i in sorted(cur_ids[k]) if i != oid]
            if others:
                i = others[0]
                note = f"Now the current name of {i} ({by_id[i]['table']})"
        if note is None and len(all_ids[k]) > 1:
            note = "Name used by more than one object - see Reused_Names"
        rw.append(note)
    rows.sort(key=lambda x: (x[1], 0 if x[2] == "LATEST" else 1, x[5], -x[3]))
    header(ws_t, 1, t_hdr)
    for r, rw in enumerate(rows, 2):
        for c, v in enumerate(rw, 1):
            ws_t.cell(row=r, column=c, value=v)
    last_t = len(rows) + 1
    add_table(ws_t, "tblTags", f"A1:{get_column_letter(len(t_hdr))}{last_t}")
    ws_t.freeze_panes = "B2"
    widths(ws_t, {"A": 30, "B": 26, "C": 9, "D": 12, "E": 11, "F": 11, "G": 16, "H": 26, "I": 26,
                  "J": 11, "K": 46})

    def tref(c):
        return f"Tag_Index!${c}$2:${c}${last_t}"

    # ---------------- Reused_Names ----------------
    r_hdr = ["Tag key", "Tag (as written)", "Category", "Objects using it",
             "Current name of", "Old name of", "Tables"]
    ws_r["A1"] = "Names used by more than one object (same normalized key)"
    ws_r["A1"].font = Font(name=ARIAL, bold=True, size=13)
    ws_r["A2"] = ("Category 1 is the site risk: a cable/item physically labelled with its OLD tag can be "
                  "mistaken for the object that carries that name today.")
    ws_r["A2"].font = Font(name=ARIAL, italic=True, color="C00000")
    header(ws_r, 4, r_hdr)
    for r, x in enumerate(reused, 5):
        for c, v in enumerate([x["key"], x["tag"], x["cat"], x["n"], x["cur"] or None, x["old"] or None,
                               x["tables"]], 1):
            ws_r.cell(row=r, column=c, value=v)
    last_r = len(reused) + 4
    add_table(ws_r, "tblReused", f"A4:G{last_r}")
    ws_r.freeze_panes = "C5"
    widths(ws_r, {"A": 24, "B": 28, "C": 58, "D": 10, "E": 34, "F": 60, "G": 26})

    # ---------------- Search ----------------
    s = ws_s
    s["A1"] = "Tag Name History - Search"
    s["A1"].font = Font(name=ARIAL, bold=True, size=16, color="1F4E78")
    s["A2"] = ("Type any tag - old or current - in the yellow cell. Upper/lower case, spaces, '-' and '_' "
               "are ignored, so 10CBE01W8001 = 10CBE01-W8001.")
    s["A2"].font = Font(name=ARIAL, italic=True, color="595959")
    labels = {4: "Search tag", 5: "Match mode", 6: "Normalized key", 7: "Objects found",
              8: "Search pattern (helper)"}
    for r, t in labels.items():
        s.cell(row=r, column=2, value=t).font = Font(name=ARIAL, bold=r in (4, 5, 7),
                                                     color="808080" if r in (6, 8) else "000000")
    s["C4"] = "30MBJ10W0001"
    s["C4"].fill = FILL_INPUT
    s["C4"].font = Font(name=ARIAL, size=14, bold=True, color="0000FF")
    s["C4"].border = Border(*(Side(style="medium"),) * 4)
    s["C4"].comment = Comment("Example value - overwrite with the tag you are looking for.", "Tag tool")
    s["C5"] = "Exact"
    s["C5"].fill = FILL_INPUT
    s["C5"].font = Font(name=ARIAL, bold=True, color="0000FF")
    dv = DataValidation(type="list", formula1='"Exact,Contains"', allow_blank=False)
    s.add_data_validation(dv)
    dv.add("C5")
    s["C6"] = f'={xl_key("C4")}'
    s["C7"] = f'=SUM({oref("Search hit")})'
    s["C7"].font = Font(name=ARIAL, bold=True, size=12)
    s["C8"] = '=IF(C6="","",IF(C5="Contains",C6,"|"&C6&"|"))'
    for c in ("C6", "C8"):
        s[c].font = F_GREY
    s["C9"] = f'=IF(C7>{SEARCH_SLOTS},"Showing first {SEARCH_SLOTS} matches - narrow the search",' \
              f'IF(AND(C4<>"",C7=0),"Not found - try Match mode = Contains",""))'
    s["C9"].font = Font(name=ARIAL, bold=True, color="C00000")

    legend = [("E4", FILL_LATEST, "Latest (current) tag"),
              ("E5", FILL_LATEST_HIT, "Latest tag = your search"),
              ("E6", FILL_OLD_HIT, "Old tag that matches your search")]
    for ref, fill, txt in legend:
        s[ref].fill = fill
        s[ref].border = BOX
        s.cell(row=s[ref].row, column=6, value=txt)
    s["E7"] = "!"
    s["E7"].font = Font(name=ARIAL, bold=True, color="C00000")
    s["E7"].alignment = Alignment(horizontal="center")
    s["F7"] = "Reuse warning column: old/new name clash with another object"

    HR = 11
    s_hdr = (["#", "Status of searched name", "LATEST TAG (current)", "Table", "Object type", "Object Id",
              "No. of old names"] + prev_hdr + ["Reuse warning (same table)", "Full history (oldest -> latest)",
                                                "Row ref (helper)"])
    scol = {h: get_column_letter(i + 1) for i, h in enumerate(s_hdr)}
    header(s, HR, s_hdr, helper_from=len(s_hdr))
    RR = scol["Row ref (helper)"]
    src_map = {"LATEST TAG (current)": "Latest tag", "Table": "Table", "Object type": "Object type",
               "Object Id": "Object Id", "No. of old names": "No. of old names",
               "Reuse warning (same table)": "Reuse warning (same table)",
               "Full history (oldest -> latest)": "Full history (oldest -> latest)"}
    src_map.update({h: h for h in prev_hdr})
    first, last = HR + 1, HR + SEARCH_SLOTS
    for r in range(first, last + 1):
        s[f"A{r}"] = f"=IF(ROW()-{HR}<=$C$7,ROW()-{HR},\"\")"
        s[f"{RR}{r}"] = f'=IF(A{r}="","",MATCH(A{r},{oref("Hit no.")},0))'
        s[f"{RR}{r}"].font = F_GREY
        lk = f'INDEX({oref("Latest key")},${RR}{r})'
        s[f"B{r}"] = (f'=IF(${RR}{r}="","",IF(IF($C$5="Contains",ISNUMBER(FIND($C$6,{lk})),{lk}=$C$6),'
                      f'"CURRENT NAME","OLD NAME - renamed"))')
        for h, src in src_map.items():
            tail = '&""' if h not in ("No. of old names",) else ""
            s[f"{scol[h]}{r}"] = f'=IF(${RR}{r}="","",INDEX({oref(src)},${RR}{r}){tail})'
        s[f"C{r}"].fill = FILL_LATEST
        s[f"C{r}"].font = Font(name=ARIAL, bold=True, color="006100")
        s[f"B{r}"].font = Font(name=ARIAL, bold=True)
        s[f"{scol['Reuse warning (same table)']}{r}"].font = Font(name=ARIAL, color="C00000")
        for c in range(1, len(s_hdr) + 1):
            s.cell(row=r, column=c).border = BOX

    def match_rule(cell):
        k = xl_key(cell)
        return f'AND({cell}<>"",IF($C$5="Contains",ISNUMBER(FIND($C$6,{k})),{k}=$C$6))'

    s.conditional_formatting.add(
        f"C{first}:C{last}",
        FormulaRule(formula=[match_rule(f"C{first}")], fill=FILL_LATEST_HIT,
                    font=Font(bold=True, color="FFFFFF"), stopIfTrue=True))
    p1, pn = scol[prev_hdr[0]], scol[prev_hdr[-1]]
    s.conditional_formatting.add(
        f"{p1}{first}:{pn}{last}",
        FormulaRule(formula=[match_rule(f"{p1}{first}")], fill=FILL_OLD_HIT, font=Font(bold=True)))
    s.conditional_formatting.add(
        f"B{first}:B{last}",
        FormulaRule(formula=[f'B{first}="OLD NAME - renamed"'], font=Font(bold=True, color="C00000")))
    s.conditional_formatting.add(
        f"B{first}:B{last}",
        FormulaRule(formula=[f'B{first}="CURRENT NAME"'], font=Font(bold=True, color="006100")))
    s.freeze_panes = f"D{first}"
    widths(s, {"A": 5, "B": 22, "C": 28, "D": 16, "E": 22, "F": 11, "G": 9})
    for h in prev_hdr:
        s.column_dimensions[scol[h]].width = 22
    s.column_dimensions[scol["Reuse warning (same table)"]].width = 45
    s.column_dimensions[scol["Full history (oldest -> latest)"]].width = 70
    s.column_dimensions[RR].width = 9
    s.row_dimensions[HR].height = 42

    # ---------------- Bulk_Convert ----------------
    b = ws_b
    b["A1"] = "Bulk convert old tags to latest tags"
    b["A1"].font = Font(name=ARIAL, bold=True, size=16, color="1F4E78")
    b["A2"] = (f"Paste up to {BULK_ROWS} tags (e.g. from an old cable schedule, redline or punch list) into "
               "column A (blue text = input). Rows 5-7 are examples - overwrite them.")
    b["A2"].font = Font(name=ARIAL, italic=True, color="595959")
    b_hdr = ["Tag to convert (paste here)", "Latest tag", "Status", "Object Id", "Table",
             "Objects using this name", "Note", "Key (helper)", "Match row (helper)"]
    header(b, 4, b_hdr, helper_from=8)
    examples = ["10UBA17RO101W8001", "30MBJ10W0001", "30BBBW2025"]
    for i, r in enumerate(range(5, 5 + BULK_ROWS)):
        if i < len(examples):
            b[f"A{r}"] = examples[i]
        b[f"A{r}"].font = F_BLUE
        b[f"A{r}"].fill = PatternFill("solid", fgColor="FFFFE0")
        b[f"H{r}"] = f'=IF(A{r}="","",{xl_key(f"A{r}")})'
        b[f"I{r}"] = f'=IF(H{r}="","",IFERROR(MATCH(H{r},{tref("B")},0),0))'
        for c in ("H", "I"):
            b[f"{c}{r}"].font = F_GREY
        g = f'OR(A{r}="",I{r}=0)'
        b[f"B{r}"] = f'=IF(A{r}="","",IF(I{r}=0,"NOT FOUND",INDEX({tref("I")},I{r})))'
        b[f"C{r}"] = (f'=IF({g},"",IF(INDEX({tref("C")},I{r})="LATEST","Already latest",'
                      f'"Old name - use latest"))')
        b[f"D{r}"] = f'=IF({g},"",INDEX({tref("F")},I{r}))'
        b[f"E{r}"] = f'=IF({g},"",INDEX({tref("G")},I{r}))'
        b[f"F{r}"] = f'=IF({g},"",INDEX({tref("J")},I{r}))'
        b[f"G{r}"] = (f'=IF({g},"",IF(F{r}>1,"AMBIGUOUS - name used by "&F{r}&'
                      f'" objects, check on Search sheet",""))')
        b[f"B{r}"].font = Font(name=ARIAL, bold=True, color="006100")
        b[f"G{r}"].font = Font(name=ARIAL, color="C00000")
    b.conditional_formatting.add(f"C5:C{4 + BULK_ROWS}", FormulaRule(
        formula=['C5="Old name - use latest"'], fill=FILL_OLD_HIT))
    b.conditional_formatting.add(f"B5:B{4 + BULK_ROWS}", FormulaRule(
        formula=['B5="NOT FOUND"'], font=Font(bold=True, color="C00000")))
    b.freeze_panes = "B5"
    widths(b, {"A": 30, "B": 28, "C": 22, "D": 11, "E": 16, "F": 11, "G": 50, "H": 22, "I": 10})

    # ---------------- Summary ----------------
    m = ws_m
    m["A1"] = "Summary - tag changes per database table"
    m["A1"].font = Font(name=ARIAL, bold=True, size=14, color="1F4E78")
    m["A2"] = f"All figures are live formulas on the Objects / Reused_Names sheets. Source: {src_name}"
    m["A2"].font = Font(name=ARIAL, italic=True, color="595959")
    m_hdr = ["Table", "Discipline", "Object type", "Objects", "Tag versions (incl. latest)",
             "Avg old names per object", "Max old names", "Objects with >=3 old names",
             "Objects with reuse warning"]
    header(m, 4, m_hdr)
    counts = defaultdict(int)
    for o in objs:
        counts[o["table"]] += 1
    tables = sorted(counts, key=lambda t: -counts[t])
    TB, NO, RW = oref("Table"), oref("No. of old names"), oref("Reuse warning (same table)")
    for r, t in enumerate(tables, 5):
        m[f"A{r}"], m[f"B{r}"], m[f"C{r}"] = t, discipline(t), table_type(t)
        m[f"D{r}"] = f"=COUNTIF({TB},A{r})"
        m[f"E{r}"] = f"=SUMIF({TB},A{r},{NO})+D{r}"
        m[f"F{r}"] = f'=IF(D{r}=0,0,SUMIF({TB},A{r},{NO})/D{r})'
        m[f"G{r}"] = f"=_xlfn.MAXIFS({NO},{TB},A{r})"
        m[f"H{r}"] = f'=COUNTIFS({TB},A{r},{NO},">=3")'
        m[f"I{r}"] = f'=COUNTIFS({TB},A{r},{RW},"?*")'
        m[f"F{r}"].number_format = "0.00"
        for c in "DEGHI":
            m[f"{c}{r}"].number_format = "#,##0"
    tr = 5 + len(tables)
    m[f"A{tr}"] = "TOTAL"
    for c in "DEHI":
        m[f"{c}{tr}"] = f"=SUM({c}5:{c}{tr-1})"
        m[f"{c}{tr}"].number_format = "#,##0"
    m[f"F{tr}"] = f"=IF(D{tr}=0,0,(E{tr}-D{tr})/D{tr})"
    m[f"F{tr}"].number_format = "0.00"
    m[f"G{tr}"] = f"=MAX(G5:G{tr-1})"
    for c in range(1, 10):
        m.cell(row=tr, column=c).font = Font(name=ARIAL, bold=True)
        m.cell(row=tr, column=c).border = Border(top=Side(style="thin"), bottom=Side(style="double"))

    d0 = tr + 3
    m[f"A{d0-1}"] = "Distribution - how many times objects were renamed"
    m[f"A{d0-1}"].font = Font(name=ARIAL, bold=True, size=12)
    header(m, d0, ["No. of old names", "Objects", "% of objects"])
    for i in range(1, n_prev + 1):
        r = d0 + i
        m[f"A{r}"] = i
        m[f"B{r}"] = f"=COUNTIF({NO},A{r})"
        m[f"C{r}"] = f"=IF($D${tr}=0,0,B{r}/$D${tr})"
        m[f"B{r}"].number_format = "#,##0"
        m[f"C{r}"].number_format = "0.0%"

    q0 = d0 + n_prev + 3
    m[f"A{q0-1}"] = "Names used by more than one object (see Reused_Names)"
    m[f"A{q0-1}"].font = Font(name=ARIAL, bold=True, size=12)
    header(m, q0, ["Category", "", "", "Names"])
    cats = sorted({x["cat"] for x in reused})
    for i, ccat in enumerate(cats, 1):
        r = q0 + i
        m[f"A{r}"] = ccat
        m[f"D{r}"] = f"=COUNTIF(Reused_Names!$C$5:$C${last_r},A{r})"
    widths(m, {"A": 22, "B": 12, "C": 34, "D": 10, "E": 14, "F": 13, "G": 11, "H": 14, "I": 14})
    m.freeze_panes = "A5"

    # ---------------- How_to_use ----------------
    h = ws_h
    h.column_dimensions["A"].width = 30
    h.column_dimensions["B"].width = 120
    lines = [
        ("TAG NAME HISTORY WORKBOOK", None, "title"),
        ("Source file", f"{src_name}  (engineering DB export 'AD_Historico cambios TAG': Tabla / Id / LastTag / OldTags)", None),
        ("Generated", date.today().isoformat(), None),
        ("Content", f"{N:,} objects in {len(counts)} DB tables, {len(rows):,} tag versions. "
                    "Every object in the export has been renamed at least once.", None),
        ("", "", None),
        ("KEY ASSUMPTION", None, "h"),
        ("History order", "OldTags is read NEWEST -> OLDEST: the first old tag is the name used just before the "
                          "latest tag; the last one is the original name. The export has no dates, so this is "
                          "inferred from the data:", None),
        ("", "- IC_CABLCODE: 'Fieldbus 1x2x0,75mm2' <- 'Fielbus 1x2x0,75mm2' <- E010 <- E005 (typo fix is the last step).", None),
        ("", "- EL_CABLE: 30BLA03W1018 <- 30BLAXXW1006 <- 30BLAW1011 (generic -> placeholder XX -> final).", None),
        ("", "- EL_CABLE: 30BMC13W1002 <- 30BMC10W1002 <- 30BMC10W1002_TEMP <- ... (temporary name freed the number).", None),
        ("", "- IC_DCS: long KKS (30CJA01GH003CA009-...) -> short form (30CJA10-...) -> current (30CJU10-...).", None),
        ("", "Worth a one-line confirmation from the E&I database admin. If it is ever reversed, only the order "
             "of the 'Previous' columns changes - the LATEST tag is always the DB field LastTag.", None),
        ("", "", None),
        ("SHEETS", None, "h"),
        ("Search", "Type any tag (old or current) in C4. Lists every object that ever carried that name, with the "
                   "LATEST tag in green and the matched old tag in yellow. Match mode 'Contains' finds partial "
                   "tags (e.g. W8001, 30BMC10).", None),
        ("Bulk_Convert", f"Paste a list of tags (up to {BULK_ROWS}) in column A -> latest tag, status, object, "
                         "and an AMBIGUOUS flag if the name was used by more than one object.", None),
        ("Objects", "One row per DB object: latest tag, number of renames, Previous 1..n (1 = most recent), "
                    "original tag, full history chain, reuse warning. Excel table: tblObjects.", None),
        ("Tag_Index", "One row per tag version (every name ever used) -> object and latest tag. Best source for "
                      "your own lookups. Excel table: tblTags. For one key, LATEST rows are sorted first.", None),
        ("Reused_Names", "Names that belong to more than one object. Category 1 (old name of one item = current "
                         "name of another item in the same table) is the real mix-up risk on site.", None),
        ("Summary", "Counts per table, rename distribution, reuse categories - all live formulas.", None),
        ("", "", None),
        ("SEARCH RULE", None, "h"),
        ("Normalized key", "Upper case, with spaces, tabs, '-' and '_' removed. 10cbe01-w8001 = 10CBE01W8001 = "
                           "10CBE01 W8001. '+', '.', '/', '(' etc. are kept.", None),
        ("Excel formula", 'UPPER(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(SUBSTITUTE(TRIM(A2),CHAR(9),""),'
                          'CHAR(160),"")," ",""),"-",""),"_",""))', None),
        ("", "", None),
        ("FORMULAS FOR YOUR OWN SHEETS", None, "h"),
        ("Latest tag of any name", '=INDEX(tblTags[Latest tag],MATCH(<key of A2>,tblTags[Tag key],0))', None),
        ("Excel 365 version", '=XLOOKUP(<key of A2>,tblTags[Tag key],tblTags[Latest tag],"not found")', None),
        ("Is it still current?", '=INDEX(tblTags[Status],MATCH(<key of A2>,tblTags[Tag key],0))   -> LATEST / OLD', None),
        ("Ambiguous name?", '=INDEX(tblTags[Objects using this name],MATCH(<key of A2>,tblTags[Tag key],0))>1', None),
        ("All old names of a tag", '=INDEX(tblObjects[Full history (oldest -> latest)],MATCH(A2,tblObjects[Latest tag],0))', None),
        ("", "<key of A2> = the normalized-key formula above with A2 as input.", None),
        ("", "", None),
        ("UPDATING", None, "h"),
        ("New DB export", "Run:  python build_tag_history.py <new_export.xlsx> Tag_History.xlsx --json tag_history.json  "
                          "(pandas + openpyxl). Rebuilds all sheets and the website data file.", None),
        ("Helper columns", "Grey headers (Latest key, All keys, Search hit, Hit no., Row ref, Key, Match row) drive "
                           "the search formulas - don't delete them.", None),
        ("Data cleaning", "Tab characters inside tags were replaced by a space and trimmed. Nothing else was changed; "
                          "placeholders such as LATER..., TBD, XXX, ELIM:..., _TEMP are kept as recorded.", None),
    ]
    for r, (a, bb, kind) in enumerate(lines, 1):
        h.cell(row=r, column=1, value=a)
        if bb is not None:
            cell = h.cell(row=r, column=2, value=bb)
            if str(bb).startswith("="):
                cell.data_type = "s"  # show example formulas as text
        h.cell(row=r, column=2).alignment = Alignment(wrap_text=True, vertical="top")
        h.cell(row=r, column=1).alignment = Alignment(vertical="top")
        if kind == "title":
            h.cell(row=r, column=1).font = Font(name=ARIAL, bold=True, size=16, color="1F4E78")
        elif kind == "h":
            h.cell(row=r, column=1).font = Font(name=ARIAL, bold=True, size=12, color="FFFFFF")
            h.cell(row=r, column=1).fill = FILL_HDR
            h.cell(row=r, column=2).fill = FILL_HDR
        else:
            h.cell(row=r, column=1).font = Font(name=ARIAL, bold=True)

    for w in (ws_o, ws_t, ws_r, ws_b, ws_m, ws_h):
        w.sheet_view.showGridLines = w in (ws_o, ws_t, ws_r)
    ws_s.sheet_view.showGridLines = False
    wb.calculation.fullCalcOnLoad = True
    wb.save(out)
    return {"objects": N, "versions": len(rows), "reused": len(reused), "n_prev": n_prev}


def export_json(objs, src_name, path):
    data = {
        "generated": date.today().isoformat(),
        "source": src_name,
        "historyOrder": "h[] is chronological: h[0] = original name, h[-1] = latest (current) tag",
        "tables": {t: {"discipline": discipline(t), "type": table_type(t)}
                   for t in sorted({o["table"] for o in objs})},
        "objects": [{"id": o["id"], "t": o["table"], "h": o["olds"][::-1] + [o["latest"]],
                     **({"w": o["warn"]} if o["warn"] else {})} for o in objs],
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("export")
    ap.add_argument("output")
    ap.add_argument("--json")
    a = ap.parse_args()
    objs = load(a.export)
    all_ids, cur_ids, reused = analyse(objs)
    import os
    src = os.path.basename(a.export)
    print(build(objs, all_ids, cur_ids, reused, src, a.output))
    if a.json:
        export_json(objs, src, a.json)
        print("JSON written:", a.json)
