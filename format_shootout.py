"""Mini project: Format shoot-out (CSV vs JSON vs Avro)
Setup:  pip install fastavro
Run:    python format_shootout.py
"""
import csv
import json
import os
import random
import time

from fastavro import parse_schema, reader, writer

N = 100_000  # 1 lakh records
CITIES = ["Chennai", "Mumbai", "Delhi", "Kolkata", "Pune"]

# ---------- Step 1: generate the records ----------
random.seed(42)  # same data on every run
records = [
    {
        "order_id": i,
        "customer_name": f"customer_{random.randint(1, 20000)}",
        "city": random.choice(CITIES),
        "amount": round(random.uniform(50, 5000), 2),
        "is_paid": random.random() > 0.2,
    }
    for i in range(1, N + 1)
]

# ---------- Step 2: define the Avro schema (version 1) ----------
schema_v1 = parse_schema({
    "type": "record",
    "name": "Order",
    "fields": [
        {"name": "order_id", "type": "int"},
        {"name": "customer_name", "type": "string"},
        {"name": "city", "type": "string"},
        {"name": "amount", "type": "double"},
        {"name": "is_paid", "type": "boolean"},
    ],
})


# ---------- Step 3: write the same records in each format ----------
def write_csv(path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)


def write_json(path):  # JSON Lines: one JSON object per line
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")


def write_avro(path, codec="null"):
    with open(path, "wb") as f:  # binary mode
        writer(f, schema_v1, records, codec=codec)


# ---------- Step 4: read each file back into typed Python objects ----------
def read_csv(path):
    with open(path, newline="", encoding="utf-8") as f:
        # CSV has no types: everything is text, so we convert by hand
        return [
            {
                "order_id": int(r["order_id"]),
                "customer_name": r["customer_name"],
                "city": r["city"],
                "amount": float(r["amount"]),
                "is_paid": r["is_paid"] == "True",
            }
            for r in csv.DictReader(f)
        ]


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def read_avro(path):
    with open(path, "rb") as f:
        return list(reader(f))


def best_time(func, path, repeats=5):
    """Fastest of several runs, to reduce noise."""
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        func(path)
        times.append(time.perf_counter() - start)
    return min(times)


write_csv("orders.csv")
write_json("orders.json")
write_avro("orders.avro")
write_avro("orders_deflate.avro", codec="deflate")

# ---------- Step 5: compare ----------
print(f"{'Format':<16}{'Size (MB)':>10}{'Read time (s)':>15}")
for name, path, func in [
    ("CSV", "orders.csv", read_csv),
    ("JSON", "orders.json", read_json),
    ("Avro", "orders.avro", read_avro),
    ("Avro (deflate)", "orders_deflate.avro", read_avro),
]:
    assert func(path) == records, f"{name} did not round-trip"
    size = os.path.getsize(path) / 1_000_000
    print(f"{name:<16}{size:>10.2f}{best_time(func, path):>15.3f}")

# ---------- Step 6: schema evolution ----------
schema_v2 = parse_schema({
    "type": "record",
    "name": "Order",
    "fields": [
        {"name": "order_id", "type": "int"},
        {"name": "customer_name", "type": "string"},
        {"name": "city", "type": "string"},
        {"name": "amount", "type": "double"},
        {"name": "is_paid", "type": "boolean"},
        {"name": "payment_mode", "type": "string", "default": "UNKNOWN"},  # new
    ],
})

with open("orders.avro", "rb") as f:  # OLD file, NEW schema
    evolved = list(reader(f, reader_schema=schema_v2))

print("\nOld file, old schema:", read_avro("orders.avro")[0])
print("Old file, new schema:", evolved[0])
assert all(r["payment_mode"] == "UNKNOWN" for r in evolved)

# ---------- Step 7: what if the new field has NO default? ----------
fields = [dict(x) for x in schema_v2["fields"]]
del fields[-1]["default"]
schema_bad = parse_schema({"type": "record", "name": "Order", "fields": fields})
try:
    with open("orders.avro", "rb") as f:
        list(reader(f, reader_schema=schema_bad))
except Exception as e:
    print(f"\nWithout a default: {type(e).__name__}: {e}")
