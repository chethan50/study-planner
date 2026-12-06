# Personalized Study Planner

A Streamlit app that turns a list of subjects, deadlines and daily free hours into a day-by-day study timetable, then adapts it as you study.

## What it does

- **Deadline-aware scheduling**: every topic gets an urgency score (priority × closeness of its due date). Each day's free hours are filled with Pomodoro sessions, most urgent topic first, re-ranked after every session.
- **Adapts to progress**: mark a session *done*, *skipped* or *need more time* and the plan is rebuilt (extra time is added for hard topics).
- **Spaced repetition**: finished topics are scheduled for review at 1, 3, 7, 14 and 30 days.
- **Natural-language commands**: "add 2 hours of physics on Friday, high priority" is parsed into subject, time, priority and date.
- **Smart recommendations and analytics**: completion rate, time per subject, at-risk topics, plus suggested resources (videos, notes, papers).
- **Study-assistant chatbot**: optional, uses the OpenAI API when you supply your own key in the sidebar.
- **Export**: download the plan as a PDF (ReportLab).

## Tech stack

Python · Streamlit · pandas · ReportLab · OpenAI API (optional)

## Run it

```bash
python -m venv venv
venv\Scripts\activate          # Windows  (source venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
streamlit run streamlit_app.py
```

The chatbot is optional. Paste your OpenAI key in the sidebar or set `OPENAI_API_KEY`. Everything else works without a key.

## Project structure

| File | Purpose |
|---|---|
| `streamlit_app.py` | UI: profile setup, topic entry, timetable, progress tracking, analytics, chatbot, PDF export |
| `simple_scheduler.py` | Core logic: urgency scoring, plan builder, spaced repetition, NLP command parser, recommendations |
