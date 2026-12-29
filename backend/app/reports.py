"""The ready-made questions. They use the same SQL runner as everything else, and need no AI."""

from pathlib import Path

from .sandbox import run_sql

_WEEKDAY = (
    "CASE strftime('%w', sold_on) WHEN '1' THEN 'Monday' WHEN '2' THEN 'Tuesday' WHEN '3' THEN 'Wednesday' "
    "WHEN '4' THEN 'Thursday' WHEN '5' THEN 'Friday' WHEN '6' THEN 'Saturday' ELSE 'Sunday' END"
)


def order_count(columns: list[str]) -> str:
    # Rows without an order number are counted as one order each.
    if "order_id" in columns:
        return "count(DISTINCT order_id) + sum(CASE WHEN order_id IS NULL THEN 1 ELSE 0 END)"
    return "count(*)"


def questions(columns: list[str]) -> list[dict]:
    found = [
        {
            "title": "How much did I sell each month?",
            "sql": "SELECT strftime('%Y-%m', sold_on) AS month, round(sum(amount), 2) AS sales_rm\n"
            "FROM sales\nGROUP BY month\nORDER BY month",
        },
        {
            "title": "Which products earn the most?",
            "sql": "SELECT product, round(sum(amount), 2) AS sales_rm\n"
            "FROM sales\nGROUP BY product\nORDER BY sales_rm DESC\nLIMIT 10",
        },
    ]
    if "quantity" in columns:
        found.append(
            {
                "title": "Which products sell the most units?",
                "sql": "SELECT product, sum(quantity) AS units\n"
                "FROM sales\nGROUP BY product\nORDER BY units DESC\nLIMIT 10",
            }
        )
    if "channel" in columns:
        found.append(
            {
                "title": "Where do my sales come from?",
                "sql": "SELECT coalesce(channel, 'Not given') AS sales_channel, round(sum(amount), 2) AS sales_rm\n"
                "FROM sales\nGROUP BY sales_channel\nORDER BY sales_rm DESC\nLIMIT 10",
            }
        )
    found.append(
        {
            "title": "Which days of the week are busiest?",
            "sql": f"SELECT {_WEEKDAY} AS weekday, round(sum(amount), 2) AS sales_rm\n"
            "FROM sales\nGROUP BY weekday\nORDER BY min((strftime('%w', sold_on) + 6) % 7)",
        }
    )
    return found


def summary(path: Path, columns: list[str]) -> dict:
    orders = order_count(columns)
    sql = f"SELECT round(sum(amount), 2), {orders}, round(sum(amount) / ({orders}), 2) FROM sales"
    sales, count, average = run_sql(path, sql).rows[0]
    return {"sales": sales, "orders": count, "average_order": average}
