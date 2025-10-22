# Microburbs Sandbox Property Dashboard (Python)

An interactive Streamlit dashboard that integrates with the Microburbs Sandbox API to visualize properties for sale by suburb. It features filtering, KPIs, charts, a map, and CSV export. Falls back to bundled sample data when the API is unavailable.

## Quickstart

1. Create and activate a virtual environment (optional but recommended):

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the app:

```bash
streamlit run app.py
```

4. In the sidebar, set your API token. For the sandbox, the token is typically `test`.

## Configuration

- Environment variable: `MB_API_TOKEN` can be set to prefill the token.
- The app uses the sandbox base URL by default: `https://www.microburbs.com.au/report_generator/api/sandbox`.
- API endpoint used: `/suburb/properties`.

API docs reference: [Microburbs Sandbox  For Sale Properties](https://www.microburbs.com.au/report_generator/api/sandbox/suburb/properties)

## Notes

- If the API request fails or returns an unexpected schema, the app seamlessly falls back to `sample_data/properties_sample.json` so you can still explore the UI.
- Sample data is synthetic and for demonstration only.

