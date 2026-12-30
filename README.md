# ShopLens

Small online sellers upload a sales file, see clear charts, and ask questions in their own words. Every answer shows the SQL it came from, and that SQL can be edited and run again.

Charts, ready-made questions and the SQL editor work without any AI. Only free-form questions use it.

## How it works

1. **Import** (`backend/app/importer.py`): reads a CSV or .xlsx file, guesses the columns from English or Malay headers, and lets the user correct them. Rows that are cancelled or cannot be read are left out, counted and shown.
2. **Store** (`store.py`): each upload becomes its own small SQLite file.
3. **Ask** (`ask.py`): Claude turns a question into one query and explains what it counts. If the query fails, it gets one more try.
4. **Run** (`sandbox.py`): runs every query, whether it came from the AI, the user or the app itself.

### Running SQL nobody has reviewed

Checking the text of a query is easy to get around, so SQLite enforces the limits:

- The file is opened read-only.
- An authorizer refuses everything except reading the `sales` table and calling a short list of functions.
- Queries stop after 2 seconds, and the size of values and results is limited.
- Each upload has its own file, so there is no other seller's data to reach.

`backend/tests/test_sandbox.py` holds the attacks this is tested against.

## Privacy

- Only the date, product, money, quantity, order number and channel are kept. Other columns, such as customer names and addresses, are not stored.
- Uploads are deleted after 24 hours, or when the user deletes them.
- For free-form questions, Anthropic receives the question, the column names, the date range and the channel names. Sales rows are never sent. The default model, `claude-opus-5-6`, requires Anthropic to retain data for 30 days.
- Anyone who has a shop's link can open it. The links are random and cannot be guessed.

## Run it

With Docker:

```
docker compose up --build
```

For free-form questions, put `ANTHROPIC_API_KEY=...` in a `.env` file next to `compose.yaml` first.

Without Docker, you need Python 3.12+ and Node 24+:

```
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app
```

```
cd frontend
npm install
npm run dev
```

Open http://localhost:3000. For free-form questions, sign in before starting the backend:

```
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
```

Each question is one or two paid API calls. `SHOPLENS_MAX_QUESTIONS_PER_DAY` (default 100) limits them, and the count starts again when the server restarts. All settings are in `backend/app/config.py`.

## Tests

```
cd backend
pytest
```

The tests use a fake AI server, so they are free.

```
cd frontend
npm test
```

These check when a result may be drawn as a chart, how numbers and dates are written, and the calls to the server. The screens themselves have no automated tests yet.

## Accuracy

**Not measured yet.** `evals/` has 20 questions about the example shop: 14 in English and 2 in Malay that can be answered, and 4 that cannot. The runner compares results with a reference query, not SQL text, because many different queries are correct.

```
cd backend
python ../evals/run.py     # makes at least 20 paid API calls
```

## Limits

- All money is treated as Malaysian ringgit.
- The amount column must hold the total for each row. If a file repeats the order total on every row of an order, sales will be counted more than once.
- Column guesses are based on common header words. They have not been tested on real marketplace exports.
- Only the first sheet of an Excel file is read.
- The interface is in English. Questions can be in any language.

## How it was made

I built this with the help of AI coding assistants.
