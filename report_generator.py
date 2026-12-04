import os
import sys
import logging
from datetime import datetime
import pandas as pd
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter, column_index_from_string
from db_client import get_configured_columns

logger = logging.getLogger("ReportGenerator.ReportGenerator")


class ReportGenerator:
    def __init__(self, config):
        self.config = config or {}
        self.reporting_config = self.config.get("reporting", {})
        self.base_dir = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(os.path.abspath(__file__))

        self.output_dir = self._resolve_path(self.reporting_config.get("output_dir", "./reports"))
        daily_raw = self.reporting_config.get("daily_output_dir")
        shift_raw = self.reporting_config.get("shift_output_dir")
        self.daily_output_dir = self._resolve_path(daily_raw) if daily_raw else os.path.join(self.output_dir, "daily")
        self.shift_output_dir = self._resolve_path(shift_raw) if shift_raw else os.path.join(self.output_dir, "shift_operator")

        self.template_title = self.reporting_config.get("template_title", "BATCHING REPORT (SHIFT WISE)")
        self.header_row_idx = self.reporting_config.get("header_row", 5)
        self.data_start_row = self.reporting_config.get("data_start_row", 6)

        for directory in (self.output_dir, self.daily_output_dir, self.shift_output_dir):
            if not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)
                logger.info(f"Created output directory: {directory}")

    def _resolve_path(self, raw_path: str) -> str:
        """Resolves a relative or absolute directory path, repairing YAML Windows backslash escapes."""
        clean = str(raw_path or "./reports").strip()
        clean = clean.replace("\u2029", "\\P").replace("\u2028", "\\L").replace("\u0085", "\\N")
        for ch in ("\ufeff", "\u200b", "\r", "\n", "\t"):
            clean = clean.replace(ch, "")
        if not os.path.isabs(clean):
            return os.path.normpath(os.path.join(self.base_dir, clean))
        return os.path.normpath(clean)

    def resolve_output_dir(self, shift_name: str, shift_def: dict = None) -> str:
        """
        Determines the target output directory for a report:
        1. Per-shift `output_dir` override in `config['shifts']` (if specified)
        2. `reporting.daily_output_dir` for Daily reports
        3. `reporting.shift_output_dir` for Shift Operator reports (Shift A, Shift B, Shift C, etc.)
        """
        if shift_def is None:
            for s in (self.config.get("shifts") or []):
                if str(s.get("name", "")).strip().lower() == str(shift_name or "").strip().lower():
                    shift_def = s
                    break

        if isinstance(shift_def, dict) and shift_def.get("output_dir"):
            target_dir = self._resolve_path(shift_def["output_dir"])
        else:
            report_type = str((shift_def or {}).get("report_type", "")).strip().lower()
            is_daily = (report_type == "daily") or ("daily" in str(shift_name or "").strip().lower())
            target_dir = self.daily_output_dir if is_daily else self.shift_output_dir

        os.makedirs(target_dir, exist_ok=True)
        return target_dir

    def generate_excel_report(self, shift_name: str, start_dt: datetime, end_dt: datetime, df: pd.DataFrame, shift_def: dict = None):
        """
        Generates and styles the Excel report dynamically from `config['columns']`.
        Adding or removing columns in `config.yaml` automatically adjusts headers,
        data columns, spacer widths (including multi-letter columns like AA, AB),
        and summary rows (AVERAGE and/or SUM).
        """
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Batching Report"

        if self.reporting_config.get("excel_gridlines", True):
            ws.views.sheetView[0].showGridLines = True

        # Styles definition
        font_family = "Arial"
        font_title = Font(name=font_family, size=12, bold=True)
        font_meta = Font(name=font_family, size=10, bold=True)
        font_header = Font(name=font_family, size=10, bold=True)
        font_data = Font(name=font_family, size=10)
        font_summary = Font(name=font_family, size=10, bold=True)

        align_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
        align_right = Alignment(horizontal="right", vertical="center")
        align_left = Alignment(horizontal="left", vertical="center")

        fill_header = PatternFill(start_color="F2F2F2", end_color="F2F2F2", fill_type="solid")
        fill_summary = PatternFill(start_color="EAEAEA", end_color="EAEAEA", fill_type="solid")

        thin_border_side = Side(style='thin', color='D3D3D3')
        double_border_side = Side(style='double', color='000000')
        border_all = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)

        border_header = Border(
            left=thin_border_side, right=thin_border_side,
            top=Side(style='thin', color='000000'),
            bottom=Side(style='thin', color='000000')
        )
        border_summary = Border(
            left=thin_border_side, right=thin_border_side,
            top=Side(style='thin', color='000000'),
            bottom=double_border_side
        )

        columns_config = [
            c for c in get_configured_columns(self.config)
            if c.get("excel_col")
        ]

        # Determine column indices cleanly (supports A..Z, AA..ZZ, etc.)
        col_indices = [column_index_from_string(str(c["excel_col"]).strip().upper()) for c in columns_config]
        max_col_idx = max(col_indices) if col_indices else 24

        # 1. Title block (Row 3)
        ws.row_dimensions[3].height = 24
        title_col = "D" if max_col_idx >= 4 else "B"
        date_col = "R" if max_col_idx >= 18 else get_column_letter(max(max_col_idx - 2, 4))
        shift_col = "T" if max_col_idx >= 20 else get_column_letter(max(max_col_idx, 6))

        ws[f"{title_col}3"] = self.template_title
        ws[f"{title_col}3"].font = font_title
        ws[f"{title_col}3"].alignment = align_left

        report_date_str = start_dt.strftime("%d-%m-%y")
        ws[f"{date_col}3"] = report_date_str
        ws[f"{date_col}3"].font = font_meta
        ws[f"{date_col}3"].alignment = align_center

        ws[f"{shift_col}3"] = shift_name.upper()
        ws[f"{shift_col}3"].font = font_meta
        ws[f"{shift_col}3"].alignment = align_center

        # 2. Write Headers (Row 5)
        ws.row_dimensions[self.header_row_idx].height = 28

        for col_def in columns_config:
            col_letter = str(col_def["excel_col"]).strip().upper()
            header_text = col_def.get("excel_header", col_def["db_field"].upper())
            cell = ws[f"{col_letter}{self.header_row_idx}"]
            cell.value = header_text
            cell.font = font_header
            cell.alignment = align_center
            cell.fill = fill_header
            cell.border = border_header

        # 3. Write Data Rows (Row 6 onwards)
        current_row = self.data_start_row

        if df.empty:
            logger.warning("No data found to write to report.")
            ws.row_dimensions[current_row].height = 20
            ws[f"{title_col}{current_row}"] = "NO DATA AVAILABLE FOR THIS TIME PERIOD"
            ws[f"{title_col}{current_row}"].font = Font(name=font_family, size=10, italic=True)
            ws[f"{title_col}{current_row}"].alignment = align_left
            current_row += 1
        else:
            for _, row in df.iterrows():
                ws.row_dimensions[current_row].height = 18

                for col_def in columns_config:
                    col_letter = str(col_def["excel_col"]).strip().upper()
                    db_field = col_def["db_field"]
                    val_type = col_def.get("type", "string")
                    num_format = col_def.get("format")

                    cell = ws[f"{col_letter}{current_row}"]
                    cell.font = font_data
                    cell.border = border_all

                    if db_field in row:
                        val = row[db_field]

                        if pd.isna(val):
                            cell.value = ""
                        elif val_type == "int":
                            cell.value = int(float(val))
                            cell.alignment = align_center
                            if num_format:
                                cell.number_format = num_format
                        elif val_type == "float":
                            cell.value = float(val)
                            cell.alignment = align_right
                            if num_format:
                                cell.number_format = num_format
                        elif val_type == "datetime":
                            if isinstance(val, str):
                                try:
                                    val = datetime.strptime(val, "%Y-%m-%d %H:%M:%S")
                                except ValueError:
                                    pass

                            if isinstance(val, datetime):
                                cell.value = val
                                cell.number_format = num_format or "DD-MM-YY-HH:MM:SS"
                            else:
                                cell.value = str(val)
                            cell.alignment = align_center
                        else:
                            cell.value = str(val)
                            cell.alignment = align_left
                    else:
                        cell.value = ""

                current_row += 1

        # 4. Write Summary Rows Dynamically (AVERAGE and/or SUM based on column flags)
        if not df.empty and columns_config:
            data_end_row = current_row - 1
            has_avg = any(c.get("avg_summary", False) for c in columns_config)
            has_sum = any(c.get("sum_summary", False) for c in columns_config)

            # Determine best column to hold the summary label (prefer datetime column, e.g. Column D)
            label_col_letter = None
            for c in columns_config:
                if c.get("type") == "datetime" and not c.get("avg_summary") and not c.get("sum_summary"):
                    label_col_letter = str(c["excel_col"]).strip().upper()
                    break
            if not label_col_letter:
                for c in columns_config:
                    if not c.get("avg_summary") and not c.get("sum_summary"):
                        label_col_letter = str(c["excel_col"]).strip().upper()
                        break

            def _write_summary_row(row_idx: int, label_text: str, flag_key: str, excel_fn: str):
                ws.row_dimensions[row_idx].height = 20
                for col_def in columns_config:
                    col_letter = str(col_def["excel_col"]).strip().upper()
                    cell = ws[f"{col_letter}{row_idx}"]
                    cell.border = border_summary
                    cell.fill = fill_summary

                    if col_def.get(flag_key, False):
                        start_cell = f"{col_letter}{self.data_start_row}"
                        end_cell = f"{col_letter}{data_end_row}"
                        cell.value = f"={excel_fn}({start_cell}:{end_cell})"
                        cell.font = font_summary
                        cell.alignment = align_right
                        if col_def.get("format"):
                            cell.number_format = col_def["format"]
                    elif label_col_letter and col_letter == label_col_letter:
                        cell.value = label_text
                        cell.font = font_summary
                        cell.alignment = align_center

            if has_avg:
                _write_summary_row(current_row, "AVERAGE", "avg_summary", "AVERAGE")
                current_row += 1
            if has_sum:
                _write_summary_row(current_row, "TOTAL", "sum_summary", "SUM")
                current_row += 1

        # 5. Set column widths dynamically (supports custom `width` per column + narrow spacers)
        col_by_letter = {
            str(c["excel_col"]).strip().upper(): c
            for c in columns_config
        }

        for c_idx in range(1, max_col_idx + 2):
            c_letter = get_column_letter(c_idx)
            if c_letter in col_by_letter:
                c_def = col_by_letter[c_letter]
                custom_width = c_def.get("width")
                if custom_width:
                    ws.column_dimensions[c_letter].width = float(custom_width)
                elif c_def.get("type") == "int":
                    ws.column_dimensions[c_letter].width = 12
                elif c_def.get("type") == "datetime":
                    ws.column_dimensions[c_letter].width = 24
                else:
                    ws.column_dimensions[c_letter].width = 14
            else:
                ws.column_dimensions[c_letter].width = 3

        date_stamp = start_dt.strftime("%Y%m%d")
        safe_shift_name = shift_name.replace(" ", "_")
        filename = f"BatchingReport_{safe_shift_name}_{date_stamp}.xlsx"
        target_dir = self.resolve_output_dir(shift_name, shift_def=shift_def)
        filepath = os.path.join(target_dir, filename)

        wb.save(filepath)
        logger.info(f"Report generated successfully: {filepath}")
        return filepath
