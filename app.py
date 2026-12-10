"""
app.py
------
Gradio Blocks-based UI for the Text-to-SQL Assistant.

Run:
    python app.py

Requires:
    GROQ_API_KEY environment variable to be set.
"""

import os
from html import escape
import pandas as pd
import gradio as gr

from db_setup import download_database, verify_database
from sql_engine import run_query

# Startup
print("[app] Ensuring Chinook database is available …")
download_database()
counts = verify_database()
print(f"[app] DB verified: {counts}")

# Sample questions (shown as clickable examples in the UI)
SAMPLE_QUESTIONS = [
    "How many artists are in the database?",
    "List all genre names.",
    "What is the most expensive track?",
    "Which albums were released by AC/DC?",
    "How many tracks does each genre have? Order by count descending.",
    "What are the top 5 best-selling tracks by total quantity sold?",
    "Which employee supports the most customers?",
    "How much total revenue was generated per country?",
    "Which 10 artists have generated the most total revenue?",
    "Which customers have spent more than the average customer?",
    "Show all Rock tracks that cost more than $1.00.",
    "Which customers have never placed an order?",
    "How many invoices were placed each year? Order by year.",
    "Show the 5 longest tracks by duration in milliseconds.",
    "What are the top 5 playlists by number of tracks?",
]

# Core handler
def handle_question(question: str, model_choice: str):
    """
    Called by Gradio on every submission.
    Returns: (sql_display, explanation, dataframe, status_html)
    """
    question = question.strip()
    if not question:
        return (
            "",
            "",
            pd.DataFrame(),
            _status_html("⚠️ Please enter a question.", "warning"),
        )

    result = run_query(question, model=model_choice)

    if result.status == "ok":
        status_html = _status_html(
            f"✅ Query returned {len(result.dataframe)} row(s).", "success"
        )
        return result.sql, result.explanation, result.dataframe, status_html

    elif result.status == "cannot_answer":
        return (
            "",
            result.explanation,
            pd.DataFrame(),
            _status_html("ℹ️ This question cannot be answered with the available data.", "info"),
        )

    elif result.status == "safety_blocked":
        return (
            result.sql,
            "",
            pd.DataFrame(),
            _status_html(f"🚫 Safety check failed: {result.error}", "error"),
        )

    elif result.status == "db_error":
        return (
            result.sql,
            result.explanation,
            pd.DataFrame(),
            _status_html(f"❌ Database error: {result.error}", "error"),
        )

    else:  # llm_error or unexpected
        return (
            "",
            "",
            pd.DataFrame(),
            _status_html(f"❌ {result.error}", "error"),
        )


def _status_html(message: str, kind: str) -> str:
    colors = {
        "success": ("#1a472a", "#d4edda", "#28a745"),
        "error":   ("#721c24", "#f8d7da", "#dc3545"),
        "warning": ("#856404", "#fff3cd", "#ffc107"),
        "info":    ("#0c5460", "#d1ecf1", "#17a2b8"),
    }
    text_color, bg_color, border_color = colors.get(kind, colors["info"])
    message = escape(str(message))
    return (
        f'<div style="padding:10px 16px; border-left: 4px solid {border_color}; '
        f'background:{bg_color}; color:{text_color}; border-radius:4px; '
        f'font-family: monospace; font-size: 14px;">{message}</div>'
    )


# UI Layout
CSS = """
/* ── Global ──────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;600&family=Syne:wght@700;800&family=DM+Sans:wght@400;500&display=swap');

:root {
    --bg:        #0e0f13;
    --surface:   #16181f;
    --surface2:  #1e2029;
    --border:    #2a2d3a;
    --accent:    #5b8dee;
    --accent2:   #e85b8d;
    --text:      #e8eaf2;
    --text-muted:#8b8fa8;
    --success:   #3ecf8e;
    --font-head: 'Syne', sans-serif;
    --font-body: 'DM Sans', sans-serif;
    --font-mono: 'JetBrains Mono', monospace;
}

body, .gradio-container {
    background: var(--bg) !important;
    font-family: var(--font-body) !important;
    color: var(--text) !important;
}

/* ── Header ──────────────────────────────────────────── */
#header {
    background: linear-gradient(135deg, #1a1d2e 0%, #0e0f13 60%);
    border-bottom: 1px solid var(--border);
    padding: 32px 40px 24px;
    margin-bottom: 8px;
}
#header h1 {
    font-family: var(--font-head);
    font-size: 2.4rem;
    font-weight: 800;
    letter-spacing: -0.5px;
    color: var(--text);
    margin: 0 0 4px;
}
#header h1 span { color: var(--accent); }
#header p {
    color: var(--text-muted);
    font-size: 0.95rem;
    margin: 0;
}

/* ── Panels ──────────────────────────────────────────── */
.panel {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 20px;
}

/* ── Labels ─────────────────────────────────────────── */
label, .label-wrap {
    font-family: var(--font-mono) !important;
    font-size: 0.78rem !important;
    color: var(--text-muted) !important;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}

/* ── Text inputs ─────────────────────────────────────── */
textarea, input[type="text"] {
    background: var(--surface2) !important;
    border: 1px solid var(--border) !important;
    border-radius: 8px !important;
    color: var(--text) !important;
    font-family: var(--font-body) !important;
    font-size: 1rem !important;
}
textarea:focus, input[type="text"]:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px rgba(91,141,238,0.15) !important;
}

/* ── Code / SQL box ──────────────────────────────────── */
.sql-box textarea {
    font-family: var(--font-mono) !important;
    font-size: 0.85rem !important;
    background: #0a0b0f !important;
    color: #88c9f2 !important;
    border-color: #2a3a5a !important;
}

/* ── Primary button ──────────────────────────────────── */
#run-btn {
    background: var(--accent) !important;
    color: #fff !important;
    font-family: var(--font-head) !important;
    font-weight: 700 !important;
    font-size: 1rem !important;
    border: none !important;
    border-radius: 8px !important;
    padding: 12px 28px !important;
    cursor: pointer;
    transition: opacity 0.2s;
}
#run-btn:hover { opacity: 0.88; }

/* ── Example pills ───────────────────────────────────── */
.gr-examples table td {
    font-size: 0.82rem !important;
    color: var(--text-muted) !important;
    background: var(--surface2) !important;
    border-color: var(--border) !important;
}
.gr-examples table td:hover {
    background: var(--surface) !important;
    color: var(--text) !important;
}

/* ── DataFrame ───────────────────────────────────────── */
.gr-dataframe table {
    background: var(--surface2) !important;
    border-color: var(--border) !important;
    font-family: var(--font-mono) !important;
    font-size: 0.82rem !important;
}
.gr-dataframe th {
    background: var(--surface) !important;
    color: var(--accent) !important;
}

/* ── Dropdown ────────────────────────────────────────── */
select {
    background: var(--surface2) !important;
    border: 1px solid var(--border) !important;
    color: var(--text) !important;
    border-radius: 6px !important;
}

/* ── Divider ─────────────────────────────────────────── */
hr { border-color: var(--border) !important; }
"""

with gr.Blocks(css=CSS, title="Text-to-SQL Assistant") as demo:

    # ── Header ────────────────────────────────────────────────────────────────
    gr.HTML("""
    <div id="header">
        <h1>🎵 Text-to-<span>SQL</span> Assistant</h1>
        <p>Ask plain-English questions about the Chinook Music Store database</p>
    </div>
    """)

    with gr.Row():
        # ── Left column: input ────────────────────────────────────────────────
        with gr.Column(scale=5):
            question_input = gr.Textbox(
                label="Your Question",
                placeholder="e.g. Which 10 artists have generated the most total revenue?",
                lines=3,
                elem_classes=["panel"],
            )

            with gr.Row():
                model_dropdown = gr.Dropdown(
                    choices=["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
                    value="llama-3.3-70b-versatile",
                    label="Model",
                    scale=2,
                )
                run_btn = gr.Button("▶  Run Query", elem_id="run-btn", scale=3)

            gr.Examples(
                examples=[[q] for q in SAMPLE_QUESTIONS],
                inputs=[question_input],
                label="💡 Sample Questions — click to try",
            )

        # ── Right column: schema hint ─────────────────────────────────────────
        with gr.Column(scale=2):
            gr.Markdown(
                """
**📐 Schema Quick Reference**

| Table | Key Columns |
|---|---|
| Artist | ArtistId, Name |
| Album | AlbumId, Title, ArtistId |
| Track | TrackId, Name, AlbumId, GenreId, Milliseconds, UnitPrice |
| Genre | GenreId, Name |
| Customer | CustomerId, FirstName, LastName, Country |
| Invoice | InvoiceId, CustomerId, InvoiceDate, Total |
| InvoiceLine | InvoiceId, TrackId, UnitPrice, Quantity |
| Employee | EmployeeId, FirstName, LastName, Title |
| Playlist | PlaylistId, Name |
| PlaylistTrack | PlaylistId, TrackId |
| MediaType | MediaTypeId, Name |
                """,
                elem_classes=["panel"],
            )

    gr.Markdown("---")

    # ── Output section ────────────────────────────────────────────────────────
    status_bar = gr.HTML(label="Status")

    with gr.Row():
        with gr.Column(scale=1):
            sql_output = gr.Textbox(
                label="⚙️  Generated SQL",
                lines=8,
                interactive=False,
                elem_classes=["sql-box"],
            )
            explanation_output = gr.Textbox(
                label="💬  Explanation",
                lines=4,
                interactive=False,
            )

        with gr.Column(scale=2):
            results_df = gr.DataFrame(
                label="📊  Query Results",
                wrap=True,
            )

    # ── Wire up ───────────────────────────────────────────────────────────────
    run_btn.click(
        fn=handle_question,
        inputs=[question_input, model_dropdown],
        outputs=[sql_output, explanation_output, results_df, status_bar],
    )
    question_input.submit(
        fn=handle_question,
        inputs=[question_input, model_dropdown],
        outputs=[sql_output, explanation_output, results_df, status_bar],
    )

    gr.Markdown(
        "<p style='text-align:center; color:#8b8fa8; font-size:0.8rem; margin-top:24px;'>"
        "All queries are read-only SELECT statements · "
        "Powered by LangChain + Groq / Llama · "
        "Chinook Music Store database"
        "</p>"
    )


# Launch
if __name__ == "__main__":
    api_key = os.environ.get("GROQ_API_KEY")
    if not api_key:
        print(
            "\n⚠️  WARNING: GROQ_API_KEY environment variable is not set.\n"
            "   Set it before running: $env:GROQ_API_KEY='your-key-here'\n"
        )
    demo.launch(
        server_name="127.0.0.1",
        server_port=7860,
        share=False,
        show_error=True,
    )
