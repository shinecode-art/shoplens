"""An invented shop, so people can try the app without uploading anything. The same rows are used by the tests."""

import csv
import io
import random
from datetime import date, timedelta

PRODUCTS = [
    ("Kopi O Drip Bag, 10 pack", 18.90, 9),
    ("Pandan Kaya Jar", 14.50, 8),
    ("Batik Tote Bag", 39.00, 5),
    ("Sambal Hitam, 200g", 16.00, 7),
    ("Rattan Coaster Set", 29.90, 3),
    ("Songket Phone Pouch", 45.00, 2),
]
CHANNELS = [("Marketplace", 6), ("Instagram", 3), ("Weekend bazaar", 2)]


def sample_csv() -> bytes:
    rng = random.Random(7)  # fixed, so the sample is always the same
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["Order ID", "Order Date", "Product Name", "Quantity", "Total (RM)", "Channel", "Order Status"])
    day, number = date(2026, 1, 1), 1000
    while day <= date(2026, 9, 30):
        busy = 1.6 if day.weekday() >= 5 else 1.0
        growth = 1 + (day.month - 1) * 0.06
        for _ in range(int(rng.uniform(0.2, 2.2) * busy * growth)):
            number += 1
            channel = rng.choices([name for name, _ in CHANNELS], [weight for _, weight in CHANNELS])[0]
            status = "Cancelled" if rng.random() < 0.04 else "Completed"
            picks = [
                rng.choices(PRODUCTS, [product[2] for product in PRODUCTS])[0] for _ in range(rng.choice([1, 1, 2]))
            ]
            for name, price, _ in dict.fromkeys(picks):  # not a set, whose order changes between runs
                units = rng.choice([1, 1, 1, 2, 3])
                writer.writerow(
                    [f"A{number}", day.strftime("%d/%m/%Y"), name, units, f"{price * units:.2f}", channel, status]
                )
        day += timedelta(days=1)
    return out.getvalue().encode()
