"""
CSV 格式转换工具
将 apikey.csv 转换为其他格式

用法:
    python convert.py txt      → apikey.txt
    python convert.py xlsx     → apikey.xlsx
    python convert.py xls      → apikey.xls
"""
import csv
import os
import sys

INPUT_FILE = "apikey.csv"


def load_data(csv_path: str) -> list[list[str]]:
    """读取 CSV 文件，返回 [[email, password, apikey], ...]"""
    rows = []
    if not os.path.exists(csv_path):
        print(f"❌ 文件不存在: {csv_path}")
        sys.exit(1)
    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for i, row in enumerate(reader):
            if i == 0 and row[0].strip().lower() == "email":
                continue  # 跳过表头
            if len(row) >= 3 and all(cell.strip() for cell in row[:3]):
                rows.append([row[0].strip(), row[1].strip(), row[2].strip()])
    return rows


def to_txt(rows: list[list[str]]):
    """导出为 TXT：每行格式 email,password,apikey"""
    out_path = "apikey.txt"
    with open(out_path, "w", encoding="utf-8") as f:
        for email, pwd, key in rows:
            f.write(f"{email},{pwd},{key}\n")
    print(f"✅ 已导出: {out_path} ({len(rows)} 条)")


def to_xlsx(rows: list[list[str]]):
    """导出为 XLSX（需安装 openpyxl）"""
    try:
        from openpyxl import Workbook
    except ImportError:
        print("❌ 需要安装 openpyxl: pip install openpyxl")
        sys.exit(1)

    out_path = "apikey.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.title = "API Keys"
    ws.append(["email", "password", "apikey"])
    for email, pwd, key in rows:
        ws.append([email, pwd, key])
    wb.save(out_path)
    wb.close()
    print(f"✅ 已导出: {out_path} ({len(rows)} 条)")


def to_xls(rows: list[list[str]]):
    """导出为 XLS（需安装 xlwt）"""
    try:
        import xlwt
    except ImportError:
        print("❌ 需要安装 xlwt: pip install xlwt")
        sys.exit(1)

    out_path = "apikey.xls"
    wb = xlwt.Workbook()
    ws = wb.add_sheet("API Keys")

    # 表头
    headers = ["email", "password", "apikey"]
    for col, h in enumerate(headers):
        ws.write(0, col, h)

    # 数据
    for row_idx, (email, pwd, key) in enumerate(rows, start=1):
        ws.write(row_idx, 0, email)
        ws.write(row_idx, 1, pwd)
        ws.write(row_idx, 2, key)

    wb.save(out_path)
    print(f"✅ 已导出: {out_path} ({len(rows)} 条)")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    fmt = sys.argv[1].lower()
    rows = load_data(INPUT_FILE)
    if not rows:
        print(f"⚠️ {INPUT_FILE} 为空或没有有效数据")
        sys.exit(1)

    if fmt == "txt":
        to_txt(rows)
    elif fmt == "xlsx":
        to_xlsx(rows)
    elif fmt == "xls":
        to_xls(rows)
    else:
        print(f"❌ 不支持的格式: {fmt}")
        print("支持的格式: txt, xlsx, xls")
        sys.exit(1)


if __name__ == "__main__":
    main()