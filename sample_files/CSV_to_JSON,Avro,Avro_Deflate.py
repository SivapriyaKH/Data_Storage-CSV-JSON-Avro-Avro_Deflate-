
import csv
import json
from fastavro import parse_schema, writer

# Step 1: Read the existing CSV file
records = []

with open("orders_100000.csv", "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)

    for row in reader:
        records.append({
            "order_id": int(row["order_id"]),
            "customer_name": row["customer_name"],
            "city": row["city"],
            "amount": float(row["amount"]),
            "is_paid": row["is_paid"] == "True"
        })

print("Total records loaded:", len(records))

# Step 2: Create JSON Lines file
with open("orders.json", "w", encoding="utf-8") as f:
    for record in records:
        f.write(json.dumps(record) + "\n")

print("JSON file created!")

# Step 3: Define Avro schema
schema = parse_schema({
    "type": "record",
    "name": "Order",
    "fields": [
        {"name": "order_id", "type": "int"},
        {"name": "customer_name", "type": "string"},
        {"name": "city", "type": "string"},
        {"name": "amount", "type": "double"},
        {"name": "is_paid", "type": "boolean"}
    ]
})

# Step 4: Create normal Avro file
with open("orders.avro", "wb") as f:
    writer(f, schema, records, codec="null")

print("Avro file created!")

# Step 5: Create compressed Avro file
with open("orders_deflate.avro", "wb") as f:
    writer(f, schema, records, codec="deflate")

print("Avro Deflate file created!")

print("\nAll files generated successfully!")
