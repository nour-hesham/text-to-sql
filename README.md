# Text-to-SQL Assistant

[Project report](reports/text_to_sql_report.pdf)

Ask questions in plain English about a music store database. The app uses a Groq-hosted Llama model to write SQL, checks the query, and displays the results in a Gradio interface.

## Features

- View the generated SQL, a short explanation, and a results table.
- Ask about artists, albums, tracks, customers, invoices, and sales.
- Choose Llama 3.3 70B or Llama 3.1 8B.
- Validate single SELECT statements before using a read-only SQLite connection.
- Try 15 sample questions or use the 21-question reference benchmark.

## Technologies

Python, LangChain, Groq, Gradio, SQLite, pandas, and sqlparse.

## Setup

Use Python 3.10 or later. A Groq API key and internet access are required for model requests; provider usage limits and charges may apply.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS / Linux:
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Set `GROQ_API_KEY` in your environment, then run from the project folder:

```bash
python app.py
```

Open [http://127.0.0.1:7860](http://127.0.0.1:7860). Enter a question, select a model, and click **Run Query**. For example: “Which 10 artists have generated the most total revenue?”

The included Chinook database is stored in `data/chinook.sqlite`. If it is absent, the app downloads it from the Chinook project. Questions and generated SQL are written to the local `query_log.txt` file.

## Data and evaluation

The supplied database contains 11 tables, including 275 artists, 347 albums, 3,503 tracks, and 59 customers.

[The benchmark](evaluation/chinook_query_benchmark.csv) contains 21 questions and reference SQL. Generated answers and judgments have not been recorded, so no model accuracy score is reported. The report explains the approach and limitations.

## Limits

Generated SQL can answer a different question from the one intended. Review the SQL and explanation before using the result. The prompt requests a row limit, but the executor does not enforce a row or time limit. Keyword checks can also reject harmless queries. This app is intended for the included sample database.

Full application operation has not been verified. The dependency file specifies compatibility ranges rather than a locked environment; hosted model availability can change.

## Checks

```bash
python -m unittest discover -s tests -v
```

These offline checks cover SQL validation, database paths and read-only access, schema caching, result parsing, and error handling. They do not measure model accuracy.

## Credits

Team: Bassant Khalid Ali, Nour Hesham, Yara Ezzeldin, and Youssef Gamal.

The [Chinook sample database](https://github.com/lerocha/chinook-database) is maintained by Luis Rocha. Its license is included in [data/LICENSE](data/LICENSE).
