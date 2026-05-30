"""Streamlit UI for LABEX quotation PDF generation."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from quotation_generator import (
    DEFAULT_CONFIG,
    ROOT,
    config_to_quotation_data,
    default_config,
    generate_quotation,
    load_config,
    save_config,
)


def parse_date(value: str | None) -> date:
    if not value:
        return date.today()
    try:
        return datetime.strptime(value, "%d-%m-%Y").date()
    except ValueError:
        return date.today()


def init_session() -> None:
    if "ready" in st.session_state:
        return
    cfg = load_config(DEFAULT_CONFIG) if DEFAULT_CONFIG.exists() else default_config()
    to_block = cfg.get("to", {})
    terms = cfg.get("terms", {})
    defaults = cfg.get("defaults", {})

    st.session_state.ready = True
    st.session_state.config = cfg
    st.session_state.ref = cfg.get("reference_number", "")
    st.session_state.use_current_date = cfg.get("use_current_date", True)
    st.session_state.fixed_date = parse_date(cfg.get("date"))
    st.session_state.kind_attn = cfg.get("kind_attn", "")
    st.session_state.brand_name = cfg.get("brand_name", "")
    st.session_state.to_name = to_block.get("name", "")
    st.session_state.address_text = "\n".join(to_block.get("address_lines", []))
    st.session_state.default_quantity = float(defaults.get("quantity", 1))
    st.session_state.qty_unit = defaults.get("qty_unit", "Pack")
    st.session_state.default_discount = float(defaults.get("discount_percent", 20))
    st.session_state.default_gst = float(defaults.get("gst_percent", 5))
    st.session_state.default_pack_size = defaults.get("pack_size", "50 ug")
    st.session_state.doc_source = cfg.get("doc_source", "")
    st.session_state.term_delivery = terms.get("delivery", "")
    st.session_state.term_freight = terms.get("freight", "")
    st.session_state.term_payment = terms.get("payment", "")
    st.session_state.term_validity = terms.get("validity", "")
    st.session_state.line_items = list(cfg.get("line_items", []))
    st.session_state.output_dir = str(ROOT / "output")
    st.session_state.output_filename = "quotation.pdf"


def apply_config(cfg: dict) -> None:
    to_block = cfg.get("to", {})
    terms = cfg.get("terms", {})
    defaults = cfg.get("defaults", {})

    st.session_state.config = cfg
    st.session_state.ref = cfg.get("reference_number", "")
    st.session_state.use_current_date = cfg.get("use_current_date", True)
    st.session_state.fixed_date = parse_date(cfg.get("date"))
    st.session_state.kind_attn = cfg.get("kind_attn", "")
    st.session_state.brand_name = cfg.get("brand_name", "")
    st.session_state.to_name = to_block.get("name", "")
    st.session_state.address_text = "\n".join(to_block.get("address_lines", []))
    st.session_state.default_quantity = float(defaults.get("quantity", 1))
    st.session_state.qty_unit = defaults.get("qty_unit", "Pack")
    st.session_state.default_discount = float(defaults.get("discount_percent", 20))
    st.session_state.default_gst = float(defaults.get("gst_percent", 5))
    st.session_state.default_pack_size = defaults.get("pack_size", "50 ug")
    st.session_state.doc_source = cfg.get("doc_source", "")
    st.session_state.term_delivery = terms.get("delivery", "")
    st.session_state.term_freight = terms.get("freight", "")
    st.session_state.term_payment = terms.get("payment", "")
    st.session_state.term_validity = terms.get("validity", "")
    st.session_state.line_items = list(cfg.get("line_items", []))


def build_config_from_session() -> dict:
    line_items = []
    for row in st.session_state.line_items:
        item = {k: v for k, v in row.items() if v is not None and v != ""}
        if "price" in item:
            item["price"] = float(item["price"])
        if "quantity" in item:
            item["quantity"] = float(item["quantity"])
        if "discount_percent" in item:
            item["discount_percent"] = float(item["discount_percent"])
        if "gst_percent" in item:
            item["gst_percent"] = float(item["gst_percent"])
        line_items.append(item)

    return {
        "reference_number": st.session_state.ref,
        "use_current_date": st.session_state.use_current_date,
        "date": (
            None
            if st.session_state.use_current_date
            else st.session_state.fixed_date.strftime("%d-%m-%Y")
        ),
        "kind_attn": st.session_state.kind_attn,
        "brand_name": st.session_state.brand_name,
        "to": {
            "name": st.session_state.to_name,
            "address_lines": [
                line.strip()
                for line in st.session_state.address_text.splitlines()
                if line.strip()
            ],
        },
        "defaults": {
            "quantity": float(st.session_state.default_quantity),
            "qty_unit": st.session_state.qty_unit,
            "discount_percent": float(st.session_state.default_discount),
            "gst_percent": float(st.session_state.default_gst),
            "pack_size": st.session_state.default_pack_size,
        },
        "line_items": line_items,
        "terms": {
            "delivery": st.session_state.term_delivery,
            "freight": st.session_state.term_freight,
            "payment": st.session_state.term_payment,
            "validity": st.session_state.term_validity,
        },
        "doc_source": st.session_state.doc_source,
        "stamp_path": "assets/stamp.png",
    }


st.set_page_config(page_title="Quotation Generator", layout="wide")
st.title("Quotation PDF Generator")
init_session()

with st.sidebar:
    st.header("Output")
    st.text_input("Output folder", key="output_dir")
    st.text_input("PDF filename", key="output_filename")

    st.divider()
    if st.button("Reload quotation.json"):
        apply_config(load_config(DEFAULT_CONFIG))
        st.rerun()

    uploaded = st.file_uploader("Load JSON config", type=["json"])
    if uploaded is not None:
        apply_config(json.loads(uploaded.getvalue().decode("utf-8")))
        st.rerun()

col_left, col_right = st.columns([2, 1])

with col_left:
    st.subheader("Header & recipient")
    c1, c2 = st.columns(2)
    with c1:
        st.text_input("Reference number", key="ref")
    with c2:
        st.checkbox("Use today's date", key="use_current_date")
        if not st.session_state.use_current_date:
            st.date_input("Quotation date", key="fixed_date")
        else:
            st.caption(f"Date: {date.today().strftime('%d-%m-%Y')}")

    st.text_input("To (name)", key="to_name")
    st.text_area("Address (one line per row)", key="address_text", height=100)
    st.text_input("Kind Attn", key="kind_attn")
    st.text_input("Brand name", key="brand_name")

with col_right:
    st.subheader("Line item defaults")
    st.number_input("Default quantity", min_value=0.0, step=1.0, key="default_quantity")
    st.text_input("Qty unit", key="qty_unit")
    st.number_input(
        "Default discount %", min_value=0.0, max_value=100.0, key="default_discount"
    )
    st.number_input("Default GST %", min_value=0.0, max_value=100.0, key="default_gst")
    st.text_input("Default pack size", key="default_pack_size")
    st.text_input("Stamp .doc path (optional)", key="doc_source")

st.subheader("Line items")
edited = st.data_editor(
    st.session_state.line_items,
    num_rows="dynamic",
    column_config={
        "category_number": st.column_config.TextColumn("Cat. No.", required=True),
        "product_description": st.column_config.TextColumn(
            "Product description", required=True
        ),
        "pack_size": st.column_config.TextColumn("Pack size"),
        "price": st.column_config.NumberColumn("Price / pack", min_value=0.0),
        "quantity": st.column_config.NumberColumn("Quantity", min_value=0.0),
        "discount_percent": st.column_config.NumberColumn(
            "Discount % (optional)", min_value=0.0, max_value=100.0
        ),
        "gst_percent": st.column_config.NumberColumn(
            "GST % (optional)", min_value=0.0, max_value=100.0
        ),
    },
    width="stretch",
)
if hasattr(edited, "to_dict"):
    st.session_state.line_items = edited.to_dict("records")
else:
    st.session_state.line_items = list(edited)

st.subheader("Terms")
t1, t2 = st.columns(2)
with t1:
    st.text_input("Delivery", key="term_delivery")
    st.text_input("Freight", key="term_freight")
with t2:
    st.text_input("Payment", key="term_payment")
    st.text_input("Validity", key="term_validity")

st.divider()
left, right = st.columns(2)

with left:
    if st.button("Generate PDF", type="primary", use_container_width=True):
        try:
            config = build_config_from_session()
            out_dir = Path(st.session_state.output_dir).expanduser().resolve()
            pdf_path = generate_quotation(
                config,
                output_dir=out_dir,
                output_filename=st.session_state.output_filename,
            )
            preview = config_to_quotation_data(
                config,
                output_dir=out_dir,
                output_filename=st.session_state.output_filename,
            )
            st.session_state.last_pdf = str(pdf_path)
            st.session_state.last_preview = preview
            st.success(f"Generated: {pdf_path}")
        except Exception as exc:
            st.error(str(exc))

with right:
    if st.button("Save quotation.json", use_container_width=True):
        save_config(build_config_from_session(), DEFAULT_CONFIG)
        st.success(f"Saved {DEFAULT_CONFIG}")

if "last_pdf" in st.session_state and Path(st.session_state.last_pdf).exists():
    preview = st.session_state.get("last_preview", {})
    if preview:
        st.info(
            f"Grand total: ₹{preview.get('grand_total', 0):,.2f} — "
            f"{preview.get('amount_in_words', '')}"
        )
    with Path(st.session_state.last_pdf).open("rb") as f:
        st.download_button(
            "Download PDF",
            data=f.read(),
            file_name=Path(st.session_state.last_pdf).name,
            mime="application/pdf",
            width="stretch",
        )
