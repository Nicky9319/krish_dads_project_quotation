"""Generate LABEX-style quotation PDFs from JSON configuration."""

from __future__ import annotations

import argparse
import json
from datetime import date
from pathlib import Path

from num2words import num2words
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "quotation.json"
DOC_SOURCE = Path("")


def _resolve_doc_source(value: str | Path | None) -> Path | None:
    if value is None:
        return None
    raw = str(value).strip()
    if not raw or raw in {".", ""}:
        return None
    path = Path(raw)
    return path if path.is_file() else None


def extract_stamp_from_doc(doc_path: Path, out_path: Path) -> Path:
    """Extract embedded signature PNG from the sample Word .doc file."""
    if not doc_path.exists():
        raise FileNotFoundError(f"Source document not found: {doc_path}")

    data = doc_path.read_bytes()
    start = data.find(b"\x89PNG\r\n\x1a\n")
    if start < 0:
        raise ValueError(f"No PNG stamp found in {doc_path}")

    iend = data.find(b"IEND", start)
    end = iend + 8 if iend >= 0 else start + 60_000
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(data[start:end])
    return out_path


def format_inr(amount: float) -> str:
    return f"{amount:,.2f}"


def format_quotation_date(d: date) -> str:
    return d.strftime("%d-%m-%Y")


def amount_to_words_inr(amount: float) -> str:
    """Convert rupee amount to Indian English words for the quotation."""
    rupees = int(round(amount))
    paise = round((amount - rupees) * 100)

    def to_title_words(number: int) -> str:
        raw = num2words(number, lang="en_IN")
        cleaned = raw.replace(",", "").replace("-", " ").replace(" and ", " ")
        return " ".join(word.capitalize() for word in cleaned.split())

    if paise:
        return (
            f"Rs. {to_title_words(rupees)} and {to_title_words(paise)} Paise Only"
        )

    return f"Rs. {to_title_words(rupees)} Only"


def resolve_date(config: dict) -> str:
    if config.get("use_current_date", True):
        return format_quotation_date(date.today())
    if config.get("date"):
        return config["date"]
    return format_quotation_date(date.today())


def calc_line_net(
    price: float,
    discount_percent: float,
    gst_percent: float,
    qty_multiplier: float = 1.0,
) -> float:
    """Net = price × qty × (1 − discount%) × (1 + GST%)."""
    base = price * qty_multiplier * (1 - discount_percent / 100)
    return round(base * (1 + gst_percent / 100), 2)


def format_percent(value: float) -> str:
    if value == int(value):
        return f"{int(value)}%"
    return f"{value:g}%"


def format_qty_display(quantity: float, unit: str = "Pack") -> str:
    """Build QTY cell text, e.g. 1 Pack, 2 Packs."""
    if quantity == int(quantity):
        count = int(quantity)
    else:
        return f"{quantity:g} {unit}"

    unit_lower = unit.lower()
    if unit_lower == "pack":
        label = "Pack" if count == 1 else "Packs"
        return f"{count} {label}"

    return f"{count} {unit}"


def resolve_line_quantity(item: dict, defaults: dict) -> tuple[float, str]:
    """
    Return (quantity for math, display string for PDF QTY column).

    Per line: quantity (number) or qty_multiplier; optional qty (display override).
    Falls back to defaults.quantity / defaults.qty_multiplier / defaults.qty.
    """
    default_unit = defaults.get("qty_unit", "Pack")

    if "quantity" in item:
        quantity = float(item["quantity"])
    elif "qty_multiplier" in item:
        quantity = float(item["qty_multiplier"])
    elif "quantity" in defaults:
        quantity = float(defaults["quantity"])
    else:
        quantity = float(defaults.get("qty_multiplier", 1))

    if "qty" in item:
        display = str(item["qty"])
    elif "qty" in defaults and "quantity" not in item and "qty_multiplier" not in item:
        display = str(defaults["qty"])
    else:
        display = format_qty_display(quantity, default_unit)

    return quantity, display


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_config(config: dict, path: Path = DEFAULT_CONFIG) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
        f.write("\n")


def default_config() -> dict:
    """Load quotation.json if present, otherwise return a minimal editable template."""
    if DEFAULT_CONFIG.exists():
        return load_config(DEFAULT_CONFIG)
    return {
        "reference_number": "",
        "use_current_date": True,
        "date": None,
        "kind_attn": "",
        "to": {"name": "", "address_lines": []},
        "brand_name": "",
        "defaults": {
            "quantity": 1,
            "qty_unit": "Pack",
            "discount_percent": 0,
            "gst_percent": 0,
            "pack_size": "",
        },
        "line_items": [],
        "terms": {
            "delivery": "",
            "freight": "",
            "payment": "",
            "validity": "",
        },
    }


def config_to_quotation_data(
    config: dict,
    root: Path = ROOT,
    output_dir: Path | str | None = None,
    output_filename: str = "quotation.pdf",
) -> dict:
    """Map quotation.json fields to the dict expected by build_pdf."""
    defaults = config.get("defaults", {})
    default_discount_percent = float(defaults.get("discount_percent", 20))
    default_gst_percent = float(defaults.get("gst_percent", 5))
    default_pack_size = defaults.get("pack_size", "50 ug")

    line_items = []
    for item in config["line_items"]:
        discount_percent = float(
            item.get("discount_percent", default_discount_percent)
        )
        gst_percent = float(item.get("gst_percent", default_gst_percent))
        quantity, qty_display = resolve_line_quantity(item, defaults)
        price = float(item["price"])

        if "net" in item:
            net = round(float(item["net"]), 2)
        else:
            net = calc_line_net(
                price, discount_percent, gst_percent, quantity
            )

        line_items.append(
            {
                "cat_no": item["category_number"],
                "description": item["product_description"],
                "pack_size": item.get("pack_size", default_pack_size),
                "price": price,
                "quantity": quantity,
                "qty": qty_display,
                "discount_percent": discount_percent,
                "gst_percent": gst_percent,
                "net": net,
            }
        )

    net_total = round(sum(row["net"] for row in line_items), 2)
    grand_total = round(net_total)
    amount_in_words = amount_to_words_inr(grand_total)

    stamp_path = root / "assets" / "stamp.png"
    output_path = Path(output_dir or root / "output") / output_filename
    doc_source = _resolve_doc_source(config.get("doc_source"))

    if doc_source is not None:
        extract_stamp_from_doc(doc_source, stamp_path)

    to_block = config["to"]

    return {
        "ref": config["reference_number"],
        "date": resolve_date(config),
        "customer": {
            "name": to_block["name"],
            "address_lines": to_block["address_lines"],
        },
        "attention": config["kind_attn"],
        "brand": config["brand_name"],
        "line_items": line_items,
        "net_total": net_total,
        "grand_total": float(grand_total),
        "amount_in_words": amount_in_words,
        "terms": config["terms"],
        "doc_source": doc_source,
        "stamp_path": stamp_path,
        "output_path": output_path,
    }


def build_pdf(data: dict) -> Path:
    output_path = Path(data["output_path"])
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2 * cm,
        bottomMargin=2 * cm,
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "QuotationTitle",
        parent=styles["Normal"],
        fontName="Times-Bold",
        fontSize=14,
        alignment=TA_CENTER,
        leftIndent=0,
        firstLineIndent=0,
        spaceAfter=8,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Times-Roman",
        fontSize=11,
        leading=14,
        alignment=TA_LEFT,
        leftIndent=0,
        firstLineIndent=0,
        bulletIndent=0,
    )
    right_style = ParagraphStyle(
        "BodyRight",
        parent=body_style,
        alignment=TA_RIGHT,
        leftIndent=0,
        firstLineIndent=0,
    )
    attention_style = ParagraphStyle(
        "Attention",
        parent=body_style,
        fontName="Times-Bold",
        fontSize=11,
        leading=14,
        alignment=TA_CENTER,
        spaceBefore=6,
        spaceAfter=8,
    )
    cell_style = ParagraphStyle(
        "TableCell",
        parent=body_style,
        fontName="Times-Roman",
        fontSize=10,
        leading=12,
        leftIndent=0,
        firstLineIndent=0,
    )
    cell_bold_style = ParagraphStyle(
        "TableCellBold",
        parent=cell_style,
        fontName="Times-Bold",
    )
    cell_right_style = ParagraphStyle(
        "TableCellRight",
        parent=cell_style,
        alignment=TA_RIGHT,
    )
    cell_bold_right_style = ParagraphStyle(
        "TableCellBoldRight",
        parent=cell_bold_style,
        alignment=TA_RIGHT,
    )
    terms_heading = ParagraphStyle(
        "TermsHeading",
        parent=body_style,
        fontName="Times-Bold",
        fontSize=11,
        leading=14,
        spaceAfter=6,
    )
    terms_line_style = ParagraphStyle(
        "TermsLine",
        parent=body_style,
        fontSize=11,
        leading=14,
        spaceAfter=2,
    )

    def full_width_table(rows: list[list], padding: int = 0) -> Table:
        table = Table(rows, colWidths=[doc.width])
        table.setStyle(
            TableStyle(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), padding),
                    ("RIGHTPADDING", (0, 0), (-1, -1), padding),
                    ("TOPPADDING", (0, 0), (-1, -1), 0),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
                ]
            )
        )
        return table

    story = []

    story.append(Paragraph("<u><b>QUOTATION</b></u>", title_style))

    half_width = doc.width / 2
    meta_table = Table(
        [
            [
                Paragraph(f"<b>Ref:</b> {data['ref']}", body_style),
                Paragraph(f"<b>Date:</b> {data['date']}", right_style),
            ]
        ],
        colWidths=[half_width, half_width],
    )
    meta_table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story.append(meta_table)
    story.append(Spacer(1, 8))

    customer = data["customer"]
    address_rows = [
        [Paragraph("To,", body_style)],
        [Paragraph(f"<b>{customer['name']}</b>", body_style)],
    ]
    for line in customer["address_lines"]:
        address_rows.append([Paragraph(line, body_style)])

    address_table = full_width_table(address_rows)
    story.append(address_table)
    story.append(
        Paragraph(
            f"<u><b>Kind Attn: {data['attention']}</b></u>",
            attention_style,
        )
    )
    salutation_table = full_width_table(
        [
            [Paragraph("Respected Ma'am / Sir,", body_style)],
            [
                Paragraph(
                    (
                        "We are pleased to quote our best prices as below. "
                        f"<b><u>Brand: {data['brand']}</u></b>"
                    ),
                    body_style,
                )
            ],
        ]
    )
    story.append(salutation_table)
    story.append(Spacer(1, 8))

    width_ratios = [1.8, 4.8, 2.2, 1.5, 1.5, 1.3, 2.4]
    ratio_total = sum(width_ratios)
    col_widths = [doc.width * w / ratio_total for w in width_ratios]
    empty = ""

    def pct_display(item: dict, key: str) -> str:
        value = item[key]
        if isinstance(value, str):
            return value
        if value == int(value):
            return f"{int(value)}%"
        return f"{value:g}%"

    table_data = [
        [
            Paragraph("<b>Cat. No.</b>", cell_bold_style),
            Paragraph("<b>Product Description</b>", cell_bold_style),
            Paragraph("<b>Price / pack</b>", cell_bold_right_style),
            Paragraph("<b>QTY</b>", cell_bold_style),
            Paragraph("<b>Discount (%)</b>", cell_bold_style),
            Paragraph("<b>GST (%)</b>", cell_bold_style),
            Paragraph("<b>Net Total (INR)</b>", cell_bold_right_style),
        ]
    ]

    for item in data["line_items"]:
        product_text = (
            f"<b>{item['description']}</b><br/>"
            f"Pack Size: {item['pack_size']}"
        )
        table_data.append(
            [
                Paragraph(item["cat_no"], cell_style),
                Paragraph(product_text, cell_style),
                Paragraph(format_inr(item["price"]), cell_right_style),
                Paragraph(item.get("qty", "1 Pack"), cell_style),
                Paragraph(
                    pct_display(item, "discount_percent"), cell_style
                ),
                Paragraph(pct_display(item, "gst_percent"), cell_style),
                Paragraph(format_inr(item["net"]), cell_right_style),
            ]
        )

    table_data.append(
        [
            empty,
            Paragraph("<b>NET Total incl. of GST</b>", cell_bold_style),
            empty,
            empty,
            Paragraph("<b>Round off</b>", cell_bold_style),
            empty,
            Paragraph(
                f"<b>{format_inr(data['grand_total'])}</b>",
                cell_bold_right_style,
            ),
        ]
    )

    items_table = Table(table_data, colWidths=col_widths, repeatRows=1)
    items_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9D9D9")),
                ("FONTNAME", (0, 0), (-1, 0), "Times-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (0, 0), (1, -1), "LEFT"),
                ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                ("ALIGN", (3, 0), (5, -1), "LEFT"),
                ("ALIGN", (6, 0), (6, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(items_table)
    story.append(Spacer(1, 10))

    story.append(
        full_width_table(
            [
                [
                    Paragraph(
                        f"<b>Amount in words:</b> {data['amount_in_words']}",
                        body_style,
                    )
                ]
            ]
        )
    )
    story.append(Spacer(1, 10))

    stamp_path = Path(data["stamp_path"])
    doc_source = _resolve_doc_source(data.get("doc_source"))
    if doc_source is not None:
        extract_stamp_from_doc(doc_source, stamp_path)

    terms = data["terms"]
    terms_lines = [
        Paragraph("<u><b>TERMS</b></u>", terms_heading),
        Paragraph(
            f"<b>Delivery:</b> {terms['delivery']}", terms_line_style
        ),
        Paragraph(f"<b>Freight:</b> {terms['freight']}", terms_line_style),
        Paragraph(f"<b>Payment:</b> {terms['payment']}", terms_line_style),
        Paragraph(f"<b>Validity:</b> {terms['validity']}", terms_line_style),
    ]
    footer_half = doc.width / 2
    inner_pad = 4

    left_cell = Table(
        [[line] for line in terms_lines],
        colWidths=[footer_half - inner_pad],
    )
    left_cell.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    right_flowables = [
        Paragraph("Thanks &amp; Regards", body_style),
        Spacer(1, 4),
    ]
    if stamp_path.exists():
        stamp = Image(str(stamp_path), width=6.8 * cm, height=2.46 * cm)
        stamp.hAlign = "LEFT"
        right_flowables.append(stamp)

    right_cell = Table(
        [[item] for item in right_flowables],
        colWidths=[footer_half - inner_pad],
    )
    right_cell.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    footer_table = Table(
        [[left_cell, right_cell]],
        colWidths=[footer_half, footer_half],
    )
    footer_table.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.5, colors.black),
                ("LINEAFTER", (0, 0), (0, 0), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), inner_pad),
                ("RIGHTPADDING", (0, 0), (-1, -1), inner_pad),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(footer_table)

    doc.build(story)
    return output_path


def generate_quotation(
    config: dict,
    output_dir: Path | str | None = None,
    output_filename: str = "quotation.pdf",
) -> Path:
    """Build quotation PDF from config dict; return path to generated file."""
    data = config_to_quotation_data(
        config,
        output_dir=output_dir,
        output_filename=output_filename,
    )
    return build_pdf(data)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate quotation PDF from JSON config."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"Path to JSON config (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Output directory (default: <project>/output)",
    )
    parser.add_argument(
        "--output-filename",
        default="quotation.pdf",
        help="Output PDF filename (default: quotation.pdf)",
    )
    args = parser.parse_args()

    config_path = args.config.resolve()
    config = load_config(config_path)
    print(f"Loading config: {config_path}")
    print(f"Reference: {config['reference_number']}")

    data = config_to_quotation_data(
        config,
        output_dir=args.output_dir,
        output_filename=args.output_filename,
    )
    path = build_pdf(data)
    print(f"Generated: {path}")
    print(f"Date: {data['date']}")
    print(f"NET total: {data['net_total']:.2f}")
    print(f"Grand total: {data['grand_total']:.2f}")
    print(f"Amount in words: {data['amount_in_words']}")


if __name__ == "__main__":
    main()
