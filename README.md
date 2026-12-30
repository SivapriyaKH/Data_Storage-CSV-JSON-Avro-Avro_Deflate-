# Format Shoot-out dashboard

## Folder structure
    format_dashboard/
    ├─ app.py               Streamlit interface and charts
    ├─ core.py              parsing, benchmarks, validation, schema evolution
    ├─ format_shootout.py   your original script, unchanged
    ├─ requirements.txt
    ├─ README.md
    └─ .streamlit/config.toml   dark theme, 200 MB upload limit

## Run on Windows (VS Code, Python 3.10+)
Unzip, open the folder in VS Code, open a terminal (PowerShell):

    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python format_shootout.py
    .venv\Scripts\python -m streamlit run app.py

The script creates the four files in this folder. The dashboard opens at http://localhost:8501.
In the sidebar, drop each file into the box with its name. Any subset works.

## Sections
- **Files**: size, record and column counts, types and parse status per file.
- **Overview**: KPI cards, updated on every upload.
- **Storage**: size chart, percentage differences and savings.
- **Read performance**: min, average and max parse time over 3 to 15 interleaved runs.
  Parsing is from memory into typed records; upload and disk time are not included.
- **Data types**: how each format carries the five fields.
- **Validation**: type-strict record comparison by order_id against the first loaded file, plus
  missing values, duplicates and type errors. Row order does not matter.
- **Schema evolution**: reads your Avro file with a new reader schema, with and without a default.
- **Compression**: plain versus Deflate Avro.
- **Data explorer**: filter, sort and preview the first 100 matches.
- **Which format?**: results from your files, then general trade-offs.

Timings differ from your script's and between machines. Close heavy programs for steadier numbers.
CSV files must be UTF-8. A file with a bad row or line is rejected with the reason shown.
