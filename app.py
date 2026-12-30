import pandas as pd
import plotly.express as px
import streamlit as st

import core

st.set_page_config(page_title="Format Shoot-out", page_icon="📊", layout="wide")
st.markdown("""<style>
html, body, [class*="st-"] {font-family: "Segoe UI Variable Text", "Segoe UI", sans-serif;}
[data-testid="stIconMaterial"] {font-family: "Material Symbols Rounded" !important;}
h1, h2, h3 {letter-spacing: -0.015em;}
[data-testid="stMetric"] {background:#1C1F23; border:1px solid #31363C; border-radius:6px; padding:14px 16px;}
</style>""", unsafe_allow_html=True)

SLOTS = {"CSV": ("orders.csv", ["csv"]), "JSON": ("orders.json", ["json", "jsonl"]),
         "Avro": ("orders.avro", ["avro"]), "Avro (deflate)": ("orders_deflate.avro", ["avro"])}
COLORS = {"CSV": "#E0A458", "JSON": "#8C9EFF", "Avro": "#4DB6AC", "Avro (deflate)": "#A5D6A7"}
PAGES = ["Files", "Overview", "Storage", "Read performance", "Data types", "Validation",
         "Schema evolution", "Compression", "Data explorer", "Which format?"]


@st.cache_resource(show_spinner="Parsing file…", max_entries=8)
def load(label, file_id, _data):
    return core.load(label, _data)


@st.cache_resource(show_spinner="Benchmarking…", max_entries=4)
def bench(ids, repeats, _files):
    return core.benchmark(_files, repeats)


@st.cache_resource(show_spinner="Comparing records…", max_entries=4)
def check(ids, _datasets):
    quality = {k: core.inspect(v) for k, v in _datasets.items()}
    return quality, core.compare(_datasets) if len(_datasets) > 1 else None


def bar(df, y, title, **kw):
    fig = px.bar(df, x="Format", y=y, title=title, color="Format", color_discrete_map=COLORS, **kw)
    fig.update_layout(template="plotly_dark", paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="rgba(0,0,0,0)", showlegend=False)
    st.plotly_chart(fig, width="stretch", theme=None)


def table(df):
    st.dataframe(df, width="stretch", hide_index=True)


# ---------- sidebar: navigation and uploads (always rendered so files persist) ----------
with st.sidebar:
    st.title("Format Shoot-out")
    page = st.radio("Section", PAGES)
    st.subheader("Upload files")
    uploads = {k: st.file_uploader(name, type=ext, key=k) for k, (name, ext) in SLOTS.items()}
    repeats = st.slider("Benchmark runs", 3, 15, 5)

raw = {k: f.getvalue() for k, f in uploads.items() if f}
ids = tuple((k, uploads[k].file_id) for k in raw)
results = {k: load(k, uploads[k].file_id, raw[k]) for k in raw}
good = {k: r for k, r in results.items() if r["ok"]}
data = {k: r["records"] for k, r in good.items()}
sizes = {k: len(raw[k]) for k in good}
quality, comparison = check(ids, data) if good else ({}, None)

st.header(page)
for k, r in results.items():
    if not r["ok"]:
        st.error(f"{uploads[k].name} ({k}) could not be read. {r['error']}. Re-generate or replace the file.")
    else:
        absent = [c for c in core.FIELDS if c not in r["columns"]]
        if absent:
            st.warning(f"{uploads[k].name} is missing columns: {', '.join(absent)}")
        if (k == "Avro" and r["codec"] != "null") or (k == "Avro (deflate)" and r["codec"] != "deflate"):
            st.warning(f"The {k} slot holds a file with codec '{r['codec']}'. Check you uploaded the right one.")
        if r["schema"]:
            found = {f["name"]: f["type"] for f in r["schema"]["fields"]}
            if found != {n: core.AVRO_TYPES[t] for n, t in core.FIELDS.items()}:
                st.warning(f"{uploads[k].name} has a different schema from the Order version 1 schema.")
if not good:
    st.info("Upload at least one of the four files in the sidebar. Run `python format_shootout.py` to create them.")
    st.stop()


def passed():
    counts = {len(v) for v in data.values()}
    return (comparison is not None and comparison["mismatched"] == 0 and len(counts) == 1
            and not any(sum(q.values()) for q, _ in quality.values()))


size_df = pd.DataFrame({"Format": list(sizes), "Bytes": list(sizes.values())})
size_df["MB"] = size_df["Bytes"] / 1e6
smallest, largest = min(sizes, key=sizes.get), max(sizes, key=sizes.get)

if page == "Files":
    for k, r in results.items():
        with st.container(border=True):
            st.subheader(f"{uploads[k].name}  ({k})")
            a, b, c, d = st.columns(4)
            a.metric("Size", f"{len(raw[k]) / 1e6:.2f} MB", f"{len(raw[k]) / 1000:,.1f} KB", delta_color="off")
            b.metric("Records", f"{len(r['records']):,}" if r["ok"] else "n/a")
            c.metric("Columns", len(r["columns"]) if r["ok"] else "n/a")
            d.metric("Parsing", "Success" if r["ok"] else "Failed")
            if r["ok"]:
                _, types = quality[k]
                table(pd.DataFrame([{"Column": col, "Python type after parsing":
                      ", ".join(sorted(types.get(col) or {type(x.get(col)).__name__ for x in r["records"][:1000]}))}
                      for col in r["columns"]]))

elif page == "Overview":
    counts = {len(v) for v in data.values()}
    c = st.columns(3) + st.columns(3)
    c[0].metric("Total records per file", f"{counts.pop():,}" if len(counts) == 1 else "Counts differ")
    c[1].metric("Uploaded formats", len({k.split()[0] for k in good}), f"{len(good)} files", delta_color="off")
    c[2].metric("Data consistency", "Needs 2+ files" if comparison is None else "Passed" if passed() else "Failed")
    c[3].metric("Smallest file", f"{sizes[smallest] / 1e6:.2f} MB", smallest, delta_color="off")
    c[4].metric("Largest file", f"{sizes[largest] / 1e6:.2f} MB", largest, delta_color="off")
    c[5].metric("Average file size", f"{size_df['MB'].mean():.2f} MB")
    bar(size_df, "MB", "File size", text_auto=".2f")

elif page == "Storage":
    bar(size_df, "MB", "File size (MB, 1 MB = 1,000,000 bytes)", text_auto=".2f")
    size_df["Larger than smallest (%)"] = (size_df["Bytes"] / sizes[smallest] - 1) * 100
    size_df["Saved vs largest (MB)"] = (sizes[largest] - size_df["Bytes"]) / 1e6
    size_df["Saved vs largest (%)"] = (1 - size_df["Bytes"] / sizes[largest]) * 100
    table(size_df.round(2))
    if len(sizes) > 1:
        st.success(f"{smallest} is the most storage-efficient: {(1 - sizes[smallest] / sizes[largest]) * 100:.1f}% "
                   f"smaller than {largest}, the largest.")
        st.caption("JSON repeats every field name on every line. CSV names them once. Avro stores the schema "
                   "once and encodes values in binary.")

elif page in ("Read performance", "Compression", "Which format?"):
    if page == "Compression" and not {"Avro", "Avro (deflate)"} <= good.keys():
        st.info("A compression comparison needs both orders.avro and orders_deflate.avro.")
        st.stop()
    times = bench(ids, repeats, {k: raw[k] for k in good})
    time_df = pd.DataFrame([{"Format": k, **v} for k, v in times.items()])
    fastest = min(times, key=lambda k: times[k]["Min"])

    if page == "Read performance":
        long = time_df.melt("Format", var_name="Run", value_name="Seconds")
        fig = px.bar(long, x="Format", y="Seconds", color="Run", barmode="group", template="plotly_dark",
                     color_discrete_sequence=["#4DB6AC", "#8C9EFF", "#E0A458"])
        fig.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", theme=None)
        time_df["Slower than fastest (%, by min)"] = (time_df["Min"] / times[fastest]["Min"] - 1) * 100
        table(time_df.round(3))
        st.caption(f"{repeats} runs each. Parsing time covers turning bytes already in memory into typed Python "
                   "records. Upload (browser to app) and disk reads are excluded and not measured. "
                   "Results are cached until files or run count change.")

    elif page == "Compression":
        plain, small = sizes["Avro"], sizes["Avro (deflate)"]
        a, b, c, d, e = st.columns(5)
        a.metric("Original", f"{plain / 1e6:.2f} MB")
        b.metric("Compressed", f"{small / 1e6:.2f} MB")
        c.metric("Space saved", f"{(plain - small) / 1e6:.2f} MB")
        d.metric("Reduction", f"{(1 - small / plain) * 100:.1f}%")
        diff = times["Avro (deflate)"]["Min"] - times["Avro"]["Min"]
        e.metric("Extra read time", f"{diff:+.3f} s", f"{diff / times['Avro']['Min'] * 100:+.1f}%", delta_color="inverse")
        bar(size_df[size_df["Format"].str.startswith("Avro")], "MB", "Avro size with and without Deflate", text_auto=".2f")
        if data["Avro"] != data["Avro (deflate)"]:
            st.warning("The two Avro files hold different records, so this is not a like-for-like comparison.")

    else:
        st.subheader("From your results")
        st.markdown(f"- **Smallest:** {smallest}, {sizes[smallest] / 1e6:.2f} MB.\n"
                    f"- **Fastest to read on this computer:** {fastest}, {times[fastest]['Min']:.3f} s (best of {repeats}).")
        if len(good) == 1:
            st.info("Only one file is loaded, so upload more to make these comparisons meaningful.")
        st.subheader("Trade-offs")
        table(pd.DataFrame([
            ["CSV", "Flat tables, spreadsheets", "Human-readable", "No types or built-in schema"],
            ["JSON Lines", "APIs, logs, data exchange", "Human-readable, nested data", "Repeats field names"],
            ["Avro", "Kafka, Hadoop and other Big Data pipelines", "Schema in file, safe evolution", "Binary, needs a library"],
            ["Avro + Deflate", "Storage and network transfer", "Smaller blocks, still splittable", "CPU cost to decompress"],
        ], columns=["Format", "Good for", "Strength", "Cost"]))
        st.write("No format wins everywhere. Pick CSV or JSON when people need to read the file, and Avro when "
                 "programs exchange large volumes and the schema will change over time. Timings depend on the "
                 "library and machine, so a smaller file is not always a faster one.")

elif page == "Data types":
    def seen(label, field):
        return ", ".join(sorted(quality[label][1][field])) if label in quality else "not uploaded"
    stored = {int: "integer", str: "string", float: "float/double", bool: "boolean"}
    table(pd.DataFrame([{"Field": f,
        "CSV": f"stored as text → {stored[t]} by manual conversion (got: {seen('CSV', f)})",
        "JSON": f"{'number' if t in (int, float) else stored[t]} (got: {seen('JSON', f)})",
        "Avro": f"schema type {core.AVRO_TYPES[t]} (got: {seen('Avro' if 'Avro' in good else 'Avro (deflate)', f)})"}
        for f, t in core.FIELDS.items()]))
    st.write("**CSV** has no types: every value is text, so the program must convert it. A naive `bool('False')` "
             "is `True`. **JSON** syntax tells strings, numbers and booleans apart, but has one number type, so "
             "int versus float depends on how it was written. **Avro** declares each type in a schema stored in "
             "the file and enforces it when writing.")

elif page == "Validation":
    if comparison is None:
        st.info("Upload at least two files to compare records. Single-file checks are shown below.")
    else:
        a, b, c, d = st.columns(4)
        a.metric("Matching records", f"{comparison['matched']:,}")
        b.metric("Mismatching records", f"{comparison['mismatched']:,}")
        c.metric("Validation", f"{int(comparison['percent'] * 100) / 100:.2f}%")
        d.metric("Status", "Passed" if passed() else "Failed")
        (st.success if passed() else st.error)("All files hold the same clean records." if passed()
                                               else "Differences or quality problems found. See below.")
    table(pd.DataFrame([{"File": k, "Records": len(data[k]), **q} for k, (q, _) in quality.items()]))
    if comparison and comparison["diffs"]:
        st.subheader(f"Differences against {comparison['base']} (first 200 or so)")
        table(pd.DataFrame(comparison["diffs"]).astype(str))

elif page == "Schema evolution":
    source = next((k for k in ("Avro", "Avro (deflate)") if k in good), None)
    if not source:
        st.info("Upload an Avro file to run this demonstration.")
        st.stop()
    st.write("The old file was written with five fields. A new **reader schema** adds `payment_mode`. "
             "The uploaded file is only read, never modified.")
    if "payment_mode" in good[source]["columns"]:
        st.warning("This file already has payment_mode. Upload the original orders.avro for the demonstration.")
        st.stop()
    a, b = st.columns(2)
    for col, title, has_default in ((a, "Scenario A: with a default", True), (b, "Scenario B: without a default", False)):
        with col:
            st.subheader(title)
            value = st.text_input("Default value", "UNKNOWN") if has_default else None
            st.json({"name": "payment_mode", "type": "string", **({"default": value} if has_default else {})})
            try:
                rows = core.evolve(raw[source], value)
                st.success("Compatible. The old records were read and the missing field was filled.")
                table(pd.DataFrame(rows))
            except Exception as e:
                st.error(f"Incompatible: {type(e).__name__}: {e}")
    st.caption("Old record as written:")
    st.json(data[source][0])

elif page == "Data explorer":
    source = st.selectbox("File to explore", list(good))
    df = pd.DataFrame(data[source])
    for col in df.columns[df.dtypes == object]:
        if df[col].map(type).nunique() > 1:
            df[col] = df[col].astype(str)
    mask = pd.Series(True, index=df.index)
    a, b, c = st.columns(3)
    query = a.text_input("Search order ID (exact)").strip()
    if query and "order_id" in df:
        mask &= df["order_id"].astype(str) == query
    if "city" in df:
        cities = b.multiselect("City", sorted(df["city"].dropna().astype(str).unique()))
        if cities:
            mask &= df["city"].astype(str).isin(cities)
    status = c.selectbox("Payment status", ["All", "Paid", "Unpaid"])
    if status != "All" and "is_paid" in df:
        mask &= df["is_paid"].astype(str) == str(status == "Paid")
    if "amount" in df:
        amount = pd.to_numeric(df["amount"], errors="coerce")
        lo, hi = float(amount.min()), float(amount.max())
        if lo < hi:
            pick = st.slider("Amount range", lo, hi, (lo, hi))
            if pick != (lo, hi):
                mask &= amount.between(*pick)
    a, b = st.columns(2)
    sort = a.selectbox("Sort all matches by", list(df.columns))
    descending = b.toggle("Descending")
    found = df[mask]
    st.metric("Matching records", f"{len(found):,}")
    table(found.sort_values(sort, ascending=not descending, kind="stable").head(100))
    st.caption("Showing the first 100 matches after sorting.")
