"""Bounded tabular profiling without model calls or dataset retention."""

import csv
import io
import math
from itertools import combinations, islice
from zipfile import BadZipFile, ZipFile

import numpy as np
from defusedxml.common import DefusedXmlException
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException


MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_COLUMNS = 60
MAX_CELL_CHARS = 16_384
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024


def normalize_row(row):
    cells = [str(cell).strip() if cell is not None else "" for cell in row]
    if any(len(cell) > MAX_CELL_CHARS for cell in cells):
        raise ValueError("A cell exceeds the 16,384-character limit")
    while cells and not cells[-1]:
        cells.pop()
    return cells


def csv_rows(data):
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV files require UTF-8 encoding") from exc
    if "\x00" in text:
        raise ValueError("CSV contains invalid binary data")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    return list(islice(csv.reader(io.StringIO(text, newline=""), dialect, strict=True), MAX_ROWS + 2))


def spreadsheet_rows(data):
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            members = archive.infolist()
            if (
                len(members) > 128
                or sum(item.file_size for item in members) > MAX_ARCHIVE_BYTES
                or any(item.flag_bits & 1 for item in members)
                or any(item.filename.lower().startswith((
                    "xl/externallinks/", "xl/embeddings/", "xl/vbaproject"
                )) for item in members)
            ):
                raise ValueError("Workbook contains unsupported content or exceeds the unpacked size limit")
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)
        try:
            if not book.worksheets:
                raise ValueError("Workbook has no worksheets")
            sheet = book.worksheets[0]
            if (sheet.max_row or 0) > MAX_ROWS + 1 or (sheet.max_column or 0) > MAX_COLUMNS:
                raise ValueError("First worksheet exceeds the row or column limit")
            rows = list(islice(sheet.iter_rows(
                max_col=MAX_COLUMNS + 1, values_only=True
            ), MAX_ROWS + 2))
            return sheet.title, rows
        finally:
            book.close()
    except (BadZipFile, InvalidFileException, DefusedXmlException,
            KeyError, OverflowError, TypeError, OSError, SyntaxError) as exc:
        raise ValueError("Invalid or unsupported XLSX workbook") from exc


def parse_table(data, extension):
    if not data or len(data) > MAX_FILE_BYTES:
        raise ValueError("Choose a non-empty file up to 2 MiB")
    sheet = None
    if extension == ".xlsx":
        sheet, raw = spreadsheet_rows(data)
    else:
        try:
            raw = csv_rows(data)
        except csv.Error as exc:
            raise ValueError("Invalid CSV quoting or field size") from exc

    if len(raw) > MAX_ROWS + 1:
        raise ValueError("Use at most 5,000 data rows")
    rows = [normalize_row(row) for row in raw]
    if not rows or not rows[0]:
        raise ValueError("The first row must contain column names")
    headers = rows.pop(0)
    width = len(headers)
    if width > MAX_COLUMNS or any(len(row) > width for row in rows):
        raise ValueError("Use at most 60 columns and provide a header for every column")
    if any(not field for field in headers) or len({field.casefold() for field in headers}) != width:
        raise ValueError("Each column needs a unique name")
    if any(len(field) > 120 for field in headers):
        raise ValueError("Column names must be 120 characters or fewer")
    return sheet, headers, [tuple(row + [""] * (width - len(row))) for row in rows]


def parse_number(value):
    try:
        parsed = float(value)
    except (ValueError, OverflowError):
        return None
    return parsed if math.isfinite(parsed) and abs(parsed) <= 1e100 else None


def numeric_summary(values):
    array = np.array(values, dtype=float)
    minimum, maximum = float(array.min()), float(array.max())
    if minimum == maximum:
        bins = [{"start": minimum, "end": maximum, "count": len(values)}]
    else:
        spread = maximum - minimum
        counts, unit_edges = np.histogram((array - minimum) / spread, bins=10, range=(0, 1))
        edges = minimum + spread * unit_edges
        bins = [{"start": float(edges[index]), "end": float(edges[index + 1]), "count": int(count)}
                for index, count in enumerate(counts)]
    return {"min": minimum, "max": maximum, "mean": float(array.mean()),
            "median": float(np.median(array)), "std_dev": float(array.std()), "histogram": bins}


def profile_dataset(data, extension):
    sheet, names, rows = parse_table(data, extension)
    columns = []
    number_columns = []
    for index, name in enumerate(names):
        values = [row[index] for row in rows]
        present = [value for value in values if value]
        summary = {
            "name": name,
            "type": "empty" if not present else "text",
            "missing": len(values) - len(present),
            "distinct": len(set(present))
        }
        if present:
            numbers = [parse_number(value) for value in values]
            numeric = [value for value in numbers if value is not None]
            if len(numeric) == len(present):
                summary["type"] = "numeric"
                summary["statistics"] = numeric_summary(numeric)
                if len(set(numeric)) > 1:
                    number_columns.append((name, numbers))
        columns.append(summary)

    correlations = []
    for (first, x), (second, y) in combinations(number_columns[:16], 2):
        paired = [(a, b) for a, b in zip(x, y) if a is not None and b is not None]
        if len(paired) < 3:
            continue
        left, right = np.asarray(paired).T
        if left.min() == left.max() or right.min() == right.max():
            continue
        with np.errstate(divide="ignore", invalid="ignore"):
            coefficient = float(np.corrcoef(left, right)[0, 1])
        if math.isfinite(coefficient):
            correlations.append({
                "first": first, "second": second, "rows": len(paired),
                "pearson": round(max(-1, min(1, coefficient)), 6)
            })
    correlations.sort(key=lambda result: abs(result["pearson"]), reverse=True)

    return {
        "worksheet": sheet,
        "rows": len(rows),
        "columns": columns,
        "duplicate_rows": len(rows) - len(set(rows)),
        "missing_cells": sum(column["missing"] for column in columns),
        "preview": [[cell[:240] for cell in row] for row in rows[:15]],
        "correlations": correlations[:12],
        "correlation_columns": min(len(number_columns), 16)
    }
