import openpyxl


def read_cases(file_path, sheet_name="cases"):
    """读取 Excel 用例。

    第 1 行是标题行(可为空),第 2 行是表头,第 3 行开始是用例。
    is_true 为真/1/TRUE 的用例才会被加载。
    data_only：是指单元格如果是公式，拿出来计算值
    """
    wb = openpyxl.load_workbook(file_path, data_only=True)
    ws = wb[sheet_name]

    headers = [cell.value for cell in ws[2]]
    cases = []
    for row in ws.iter_rows(min_row=3, values_only=True):
        #整行全是空，就跳过
        if all(value is None for value in row):
            continue
        case = dict(zip(headers, row))
        if _enabled(case.get("is_true")):
            cases.append(case)

    wb.close()
    return cases


def _enabled(value) -> bool:
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}
