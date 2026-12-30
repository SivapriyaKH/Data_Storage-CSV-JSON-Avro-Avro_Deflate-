"""Parsing, benchmarking, validation and schema evolution (no UI code)."""
import csv, gc, io, json, time
from collections import Counter
from fastavro import parse_schema, reader

FIELDS = {"order_id": int, "customer_name": str, "city": str, "amount": float, "is_paid": bool}
AVRO_TYPES = {int: "int", str: "string", float: "double", bool: "boolean"}


def schema(extra=None):
    fields = [{"name": k, "type": AVRO_TYPES[t]} for k, t in FIELDS.items()]
    return parse_schema({"type": "record", "name": "Order", "fields": fields + ([extra] if extra else [])})


def _convert(key, text):
    """CSV is all text. Bad values stay as text so validation can report them."""
    if text is None or text == "":
        return None
    kind = FIELDS.get(key, str)
    if kind is bool:
        return {"True": True, "False": False}.get(text, text)
    try:
        return kind(text)
    except ValueError:
        return text


def parse_csv(data):
    rows = csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)
    out = []
    for r in rows:
        if None in r:
            raise ValueError(f"Line {rows.line_num}: more values than header columns")
        out.append({k: _convert(k, v) for k, v in r.items()})
    return out, list(rows.fieldnames or [])


def parse_json(data):
    out, cols = [], {}
    for n, line in enumerate(data.decode("utf-8-sig").split("\n"), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON on line {n}: {e.msg}") from e
        if not isinstance(row, dict):
            raise ValueError(f"Line {n} is not a JSON object (JSON Lines needs one object per line)")
        cols.update(dict.fromkeys(row))
        out.append(row)
    return out, list(cols)


def parse_avro(data):
    r = reader(io.BytesIO(data))
    cols = [f["name"] for f in r.writer_schema["fields"]]
    return list(r), cols


PARSERS = {"CSV": parse_csv, "JSON": parse_json, "Avro": parse_avro, "Avro (deflate)": parse_avro}


def load(label, data):
    """Returns a result dict; never raises."""
    res = {"ok": False, "error": None, "records": [], "columns": [], "codec": None, "schema": None}
    try:
        if not data:
            raise ValueError("The file is empty")
        res["records"], res["columns"] = PARSERS[label](data)
        if label.startswith("Avro"):
            r = reader(io.BytesIO(data))
            res["codec"], res["schema"] = r.codec, r.writer_schema
        if not res["records"]:
            raise ValueError("No records found")
        res["ok"] = True
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"
    return res


def benchmark(files, repeats):
    """files: {label: bytes}. Times parsing from memory, so upload and disk are excluded.
    Formats are interleaved so a slow moment on the PC does not hit only one of them."""
    times = {k: [] for k in files}
    for _ in range(repeats):
        for label, data in files.items():
            gc.collect()
            start = time.perf_counter()
            rows = PARSERS[label](data)
            times[label].append(time.perf_counter() - start)
            del rows
    return {k: {"Min": min(v), "Average": sum(v) / len(v), "Max": max(v)} for k, v in times.items()}


def inspect(records):
    """Quality checks for one file."""
    ids = Counter(repr(r.get("order_id")) for r in records if r.get("order_id") is not None)
    missing, bad, types = 0, 0, {k: set() for k in FIELDS}
    for r in records:
        for k, t in FIELDS.items():
            v = r.get(k)
            if v is None or v == "":
                missing += 1
            else:
                types[k].add(type(v).__name__)
                bad += type(v) is not t
    return {"Missing values": missing, "Duplicate order IDs": sum(n - 1 for n in ids.values()),
            "Type errors": bad}, types


def compare(datasets):
    """Record-level comparison by order_id against the first file (type-strict)."""
    def index(rows):
        out = {}
        for i, r in enumerate(rows):
            key = r.get("order_id")
            out.setdefault(f"row {i + 1}" if key is None else repr(key), []).append(r)
        return out

    def signature(group):
        return sorted(repr(sorted(r.items())) for r in group)

    idx = {k: index(v) for k, v in datasets.items()}
    base, *others = idx
    keys = set().union(*idx.values())
    matched, diffs, bad = 0, [], 0
    for key in keys:
        ref, same = idx[base].get(key), True
        for name in others:
            got = idx[name].get(key)
            if ref and got and signature(ref) == signature(got):
                continue
            same = False
            if len(diffs) >= 200:
                continue
            if not ref or not got:
                diffs.append({"order_id": key, "File": name, "Field": "record",
                              base: "present" if ref else "absent", "Other": "present" if got else "absent"})
                continue
            a, b = ref[0], got[0]
            for f in sorted(set(a) | set(b)):
                if repr(a.get(f)) != repr(b.get(f)):
                    diffs.append({"order_id": key, "File": name, "Field": f,
                                  base: repr(a.get(f)), "Other": repr(b.get(f))})
        matched += same
        bad += not same
    return {"matched": matched, "mismatched": bad, "percent": 100 * matched / len(keys), "diffs": diffs, "base": base}


def evolve(data, default):
    """Read an old file with a new reader schema. default=None means no default. File is not modified."""
    field = {"name": "payment_mode", "type": "string"}
    if default is not None:
        field["default"] = default
    rows = []
    for row in reader(io.BytesIO(data), reader_schema=schema(field)):
        rows.append(row)
        if len(rows) == 5:
            break
    return rows
