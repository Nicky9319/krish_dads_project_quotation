# LABEX Quotation PDF Generator

Generate professional quotation PDFs (LABEX layout) from a JSON config file or a Streamlit web form.

## Features

- PDF layout matching the LABEX quotation template (header, 7-column table, terms + signature)
- JSON-driven configuration (`quotation.json`)
- Automatic net calculation: `price × quantity × (1 − discount%) × (1 + GST%)`
- Amount in words via `num2words` (Indian English)
- Streamlit UI to edit all fields, pick output folder, and download PDF
- Signature stamp from `assets/stamp.png` (included)

## Project structure

```
quotation-generator/
├── quotation_generator.py   # Core PDF + JSON logic (single module)
├── streamlit_app.py         # Web UI
├── quotation.json           # Default config (edit or use UI)
├── assets/
│   └── stamp.png            # Signature block image
├── output/                  # Default PDF output (gitignored)
├── requirements.txt         # pip dependencies
├── pyproject.toml           # uv/pip project metadata
└── README.md
```

## Requirements

- Python **3.13+**
- [uv](https://docs.astral.sh/uv/) (recommended) or pip

## Setup

### Option A: uv (recommended)

```bash
cd quotation-generator
uv sync
```

### Option B: pip

```bash
cd quotation-generator
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

### 1. Streamlit UI (easiest)

```bash
uv run streamlit run streamlit_app.py
```

- Edit reference, date, recipient, line items, terms
- Set **output folder** and **filename** in the sidebar
- Click **Generate PDF**, then **Download PDF**
- **Save quotation.json** to persist settings

### 2. Command line (JSON)

Edit `quotation.json`, then:

```bash
uv run python quotation_generator.py
```

Custom output location:

```bash
uv run python quotation_generator.py \
  --config quotation.json \
  --output-dir ./output \
  --output-filename my_quotation.pdf
```

## JSON configuration

| Field | Description |
|-------|-------------|
| `reference_number` | Ref line on PDF |
| `use_current_date` | `true` → today (`DD-MM-YYYY`) |
| `date` | Fixed date if `use_current_date` is `false` |
| `kind_attn` | Kind Attn name |
| `to.name` / `to.address_lines` | Recipient |
| `brand_name` | Brand in intro line |
| `defaults` | Default quantity, discount %, GST %, pack size |
| `line_items[]` | Products (see below) |
| `terms` | Delivery, freight, payment, validity |
| `doc_source` | Optional path to `.doc` to re-extract stamp PNG |

### Line item fields

```json
{
  "category_number": "HY-P7025",
  "product_description": "IFN-gamma Protein, Human",
  "pack_size": "50 ug",
  "price": 12960.0,
  "quantity": 1,
  "discount_percent": 20,
  "gst_percent": 5
}
```

- `quantity` — numeric multiplier for price
- `discount_percent` / `gst_percent` — optional per line (else use `defaults`)
- `net` — optional manual override (skips auto calculation)

### Updating the stamp image

Replace `assets/stamp.png`, or set `doc_source` in JSON to a Word `.doc` that embeds the signature PNG (extracted on generate).

## Push to a remote repository

```bash
cd quotation-generator
git init
git add .
git commit -m "Initial commit: LABEX quotation PDF generator"
git remote add origin <your-repo-url>
git push -u origin main
```

## License

Internal use — Labex Corporation.
