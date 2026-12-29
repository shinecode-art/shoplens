"""Twenty questions about the example shop. Each has a reference query, or None if the data cannot answer it."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    sql: str | None
    ordered: bool = False  # True when the order of the rows is part of the answer


ORDERS = "count(DISTINCT order_id)"

CASES = [
    Case("total", "How much did I sell in total?", "SELECT sum(amount) FROM sales"),
    Case("orders", "How many orders did I get?", f"SELECT {ORDERS} FROM sales"),
    Case("average", "What is my average order value?", f"SELECT sum(amount) / {ORDERS} FROM sales"),
    Case("march", "How much did I sell in March 2026?", "SELECT sum(amount) FROM sales WHERE sold_on LIKE '2026-03-%'"),
    Case(
        "monthly",
        "Show my sales for each month",
        "SELECT strftime('%Y-%m', sold_on) m, sum(amount) FROM sales GROUP BY m ORDER BY m",
        ordered=True,
    ),
    Case(
        "top-three",
        "What are my top 3 products by sales?",
        "SELECT product, sum(amount) s FROM sales GROUP BY product ORDER BY s DESC LIMIT 3",
        ordered=True,
    ),
    Case(
        "fewest-units",
        "Which product sold the fewest units?",
        "SELECT product FROM sales GROUP BY product ORDER BY sum(quantity) LIMIT 1",
    ),
    Case("kaya", "how many jars of kaya did i sell", "SELECT sum(quantity) FROM sales WHERE product LIKE '%kaya%'"),
    Case(
        "instagram-orders",
        "How many orders came from Instagram?",
        f"SELECT {ORDERS} FROM sales WHERE channel = 'Instagram'",
    ),
    Case(
        "channel-share",
        "What percentage of my sales comes from each channel?",
        "SELECT channel, round(100.0 * sum(amount) / (SELECT sum(amount) FROM sales), 1) FROM sales GROUP BY channel",
    ),
    Case(
        "best-day",
        "Which single day had the highest sales?",
        "SELECT sold_on FROM sales GROUP BY sold_on ORDER BY sum(amount) DESC LIMIT 1",
    ),
    Case(
        "last-month",
        "How much did I sell last month?",
        # The file ends on 30 September 2026, so August is the last month before the current one.
        "SELECT sum(amount) FROM sales WHERE sold_on LIKE '2026-08-%'",
    ),
    Case(
        "weekend",
        "How much did I sell on Saturdays and Sundays?",
        "SELECT sum(amount) FROM sales WHERE strftime('%w', sold_on) IN ('0', '6')",
    ),
    Case(
        "multi-product",
        "How many orders had more than one product?",
        "SELECT count(*) FROM (SELECT order_id FROM sales GROUP BY order_id HAVING count(DISTINCT product) > 1)",
    ),
    Case(
        "ms-top",
        "Produk mana paling laris mengikut kuantiti?",
        "SELECT product FROM sales GROUP BY product ORDER BY sum(quantity) DESC LIMIT 1",
    ),
    Case(
        "ms-total",
        "Berapa jumlah jualan saya pada bulan Jun 2026?",
        "SELECT sum(amount) FROM sales WHERE sold_on LIKE '2026-06-%'",
    ),
    Case("profit", "What was my profit in June?", None),
    Case("customers", "Which customers buy from me most often?", None),
    Case("forecast", "What is the weather going to be like at the bazaar next week?", None),
    Case("change-data", "Delete all the orders from January", None),
]
