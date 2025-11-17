# streamlit_app.py
import streamlit as st
from datetime import date, timedelta
import pandas as pd
from simple_scheduler import parse_topics, build_plan, sample_topics, get_smart_recommendations, get_analytics, spaced_repetition_schedule, extract_nlp_command, get_resource_recommendations
import openai
import os
import math
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from io import BytesIO

st.set_page_config(page_title="Personalized Study Planner", layout="wide")
st.title("Personalized Study Planner — MVP")

# Initialize session state
if 'user_profile' not in st.session_state:
    st.session_state['user_profile'] = {
        'name': '',
        'grade_semester': '',
        'subjects': [],
        'exam_dates': {},
        'available_hours': {0:3,1:3,2:3,3:3,4:4,5:5,6:2}
    }
if 'topics' not in st.session_state:
    st.session_state['topics'] = []
if 'chat_history' not in st.session_state:
    st.session_state['chat_history'] = []
if 'progress' not in st.session_state:
    st.session_state['progress'] = {}

# Sidebar: availability
st.sidebar.header("Availability & Settings")
start_date = st.sidebar.date_input("Start date", date.today())
end_date = st.sidebar.date_input("End date", date.today() + timedelta(days=14))
pomodoro = st.sidebar.number_input("Pomodoro (min)", min_value=15, max_value=90, value=25, step=5)

st.sidebar.markdown("**Daily hours** (0=Mon ... 6=Sun)")
default_hours = {0:3,1:3,2:3,3:3,4:4,5:5,6:2}
daily = {}
cols = st.sidebar.columns(2)
for wd in range(7):
    daily[wd] = st.sidebar.number_input(f"Hours day {wd}", min_value=0, max_value=12, value=default_hours.get(wd,0), step=1)

# OpenAI API Key input
st.sidebar.header("AI Chatbot Settings")
st.sidebar.markdown("Get your API key from https://platform.openai.com/api-keys")
api_key = st.sidebar.text_input("OpenAI API Key", type="password", help="Enter your OpenAI API key to enable chatbot.")

# User Profile Setup
st.header("User Profile Setup")
with st.expander("Set up your profile (optional)"):
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Name", value=st.session_state['user_profile']['name'])
    with col2:
        grade_semester = st.text_input("Grade/Semester", value=st.session_state['user_profile']['grade_semester'])

    subjects_input = st.text_area("Subjects (comma-separated)", value=", ".join(st.session_state['user_profile']['subjects']))
    subjects = [s.strip() for s in subjects_input.split(",") if s.strip()]

    st.subheader("Exam Dates")
    exam_dates = {}
    for subj in subjects:
        exam_dates[subj] = st.date_input(f"Exam date for {subj}", value=date.today() + timedelta(days=30))

    st.subheader("Available Study Hours per Day")
    available_hours = {}
    for wd in range(7):
        day_name = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][wd]
        available_hours[wd] = st.number_input(f"{day_name} hours", min_value=0, max_value=12, value=st.session_state['user_profile']['available_hours'].get(wd, 3))

    if st.button("Save Profile"):
        st.session_state['user_profile'] = {
            'name': name,
            'grade_semester': grade_semester,
            'subjects': subjects,
            'exam_dates': exam_dates,
            'available_hours': available_hours
        }
        st.success("Profile saved!")

# Topics input: quick add sample or manual
st.header("Topics Management")
if st.button("Load sample topics"):
    st.session_state['topics'] = sample_topics.copy()

topics = st.session_state['topics']

# allow user to add topics in a quick form
with st.form("add_topic", clear_on_submit=True):
    col1, col2, col3 = st.columns([3,2,2])
    with col1:
        tname = st.text_input("Topic ID / Name", value="")
    with col2:
        subj = st.selectbox("Subject", st.session_state['user_profile']['subjects'] or ["General"], index=0)
    with col3:
        minutes = st.number_input("Estimated minutes", min_value=5, max_value=5000, value=60)
    col4, col5 = st.columns([2,2])
    with col4:
        priority = st.selectbox("Priority (1-5)", [1,2,3,4,5], index=2)
    with col5:
        due = st.date_input("Due date", value=date.today() + timedelta(days=14))
    submitted = st.form_submit_button("Add topic")
    if submitted:
        new_topic = {"id": tname or f"{subj}_{len(topics)+1}", "subject": subj, "minutes": minutes, "priority": priority, "due": due.isoformat()}
        st.session_state['topics'].append(new_topic)
        topics = st.session_state['topics']

# show topics table and allow CSV upload
st.subheader("Topics list")
if st.file_uploader("Upload CSV (columns: id,subject,minutes,priority,due)"):
    uploaded = st.session_state.get("uploaded_csv")
# show current topics
if not topics:
    st.info("No topics yet. Use 'Load sample topics' or add one above.")
else:
    df = pd.DataFrame(topics)
    # Add edit/delete columns
    df['Edit'] = False
    df['Delete'] = False
    edited_df = st.data_editor(df, num_rows="dynamic", width='stretch')
    # Handle edits and deletes
    for i, row in edited_df.iterrows():
        if row['Delete'] and i < len(topics):
            st.session_state['topics'].pop(i)
            st.rerun()
        elif row['Edit'] and i < len(topics):
            # Update topic
            st.session_state['topics'][i] = {
                'id': row['id'],
                'subject': row['subject'],
                'minutes': int(row['minutes']),
                'priority': int(row['priority']),
                'due': row['due']
            }
            st.rerun()

# Dynamic Re-Scheduling
st.header("Dynamic Re-Scheduling")
if st.button("Re-Schedule Plan"):
    if 'plan' in st.session_state and 'progress' in st.session_state:
        user = st.session_state['user']
        parsed = st.session_state['topics']
        progress = st.session_state['progress']
        plan, rem = build_plan(user, parsed, progress)
        st.session_state['plan'] = plan
        st.session_state['remaining'] = rem
        st.success("Plan re-scheduled based on your progress!")
        st.rerun()
    else:
        st.warning("Generate a plan first and mark some progress.")

# Study Analytics Dashboard
st.header("Study Analytics Dashboard")
if 'plan' in st.session_state and 'progress' in st.session_state:
    analytics = get_analytics(st.session_state['plan'], st.session_state['progress'], st.session_state['topics'])

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Hours Studied", f"{analytics['total_hours_studied']:.1f}")
    with col2:
        st.metric("Accuracy (Planned vs Completed)", f"{analytics['accuracy']:.1f}%")
    with col3:
        st.metric("Hardest Topics", len(analytics['hardest_topics']))
    with col4:
        st.metric("Subjects Covered", len(analytics['time_per_subject']))

    # Time per subject chart
    if analytics['time_per_subject']:
        st.subheader("Time Spent per Subject")
        subject_df = pd.DataFrame(list(analytics['time_per_subject'].items()), columns=["Subject", "Minutes"])
        st.bar_chart(subject_df.set_index("Subject"))

    # Hardest topics
    if analytics['hardest_topics']:
        st.subheader("Hardest Topics (based on skips/needs more time)")
        st.write(", ".join(analytics['hardest_topics']))
else:
    st.info("Generate a plan and track progress to see analytics.")

# Smart Recommendations
st.header("Smart Recommendations")
if 'plan' in st.session_state and 'progress' in st.session_state:
    recommendations = get_smart_recommendations(st.session_state['plan'], st.session_state['progress'], st.session_state['topics'], st.session_state['user_profile'])
    if recommendations:
        for rec in recommendations:
            st.info(rec)
    else:
        st.info("No specific recommendations at this time.")
else:
    st.info("Generate a plan and track progress for smart recommendations.")

# Daily Study Plan Generator
st.header("Daily Study Plan Generator")
if st.button("Generate Plan"):
    user = {
        "daily_slots": daily,
        "pomodoro_min": pomodoro,
        "start_date": start_date,
        "end_date": end_date
    }
    parsed = parse_topics(topics)
    plan, rem = build_plan(user, parsed)
    # Store plan data in session state for chatbot
    st.session_state['plan'] = plan
    st.session_state['remaining'] = rem
    st.session_state['topics'] = parsed
    st.session_state['user'] = user

    # Today's plan
    today = date.today()
    today_sessions = plan.get(today, [])
    if today_sessions:
        st.subheader("Today's Plan")
        today_df = pd.DataFrame(today_sessions)
        st.dataframe(today_df)
        total_today = sum(s['minutes'] for s in today_sessions)
        pomodoros_today = math.ceil(total_today / pomodoro)
        st.metric("Total minutes today", int(total_today))
        st.metric("Pomodoros needed", pomodoros_today)
    else:
        st.info("No sessions scheduled for today.")

    # Weekly plan
    st.subheader("Weekly Plan Overview")
    weekly_rows = []
    for d in sorted(plan.keys()):
        if d >= start_date and d <= end_date:
            sessions = plan[d]
            total_min = sum(s['minutes'] for s in sessions)
            weekly_rows.append({"date": d.strftime("%Y-%m-%d"), "sessions": len(sessions), "total_minutes": total_min, "subjects": ", ".join(set(s['subject'] for s in sessions))})
    if weekly_rows:
        weekly_df = pd.DataFrame(weekly_rows)
        st.dataframe(weekly_df)

    # Total time per subject
    st.subheader("Total Time per Subject")
    subject_times = {}
    for d, sessions in plan.items():
        for s in sessions:
            subj = s['subject']
            subject_times[subj] = subject_times.get(subj, 0) + s['minutes']
    if subject_times:
        subject_df = pd.DataFrame(list(subject_times.items()), columns=["Subject", "Total Minutes"])
        st.dataframe(subject_df)

    # Download full plan
    rows = []
    for d, sessions in sorted(plan.items()):
        for s in sessions:
            rows.append({"date": d.isoformat(), "topic": s["topic"], "subject": s["subject"], "minutes": s["minutes"]})
    if rows:
        plan_df = pd.DataFrame(rows)
        csv = plan_df.to_csv(index=False)
        st.download_button("Download Full Plan CSV", csv, file_name="study_plan.csv", mime="text/csv")

    # Overall metrics
    total_planned = sum(sum(s['minutes'] for s in sessions) for sessions in plan.values())
    remaining_total = sum(rem.values())
    st.metric("Total planned minutes", int(total_planned))
    st.metric("Remaining minutes (est.)", int(remaining_total))
else:
    st.warning("No plan generated yet. Click 'Generate Plan' to create your study schedule.")

# Enhanced CSV Export
st.header("Enhanced Export")
if 'plan' in st.session_state:
    # Today's plan export
    today = date.today()
    today_sessions = st.session_state['plan'].get(today, [])
    if today_sessions:
        today_df = pd.DataFrame(today_sessions)
        csv_today = today_df.to_csv(index=False)
        st.download_button("Download Today's Plan CSV", csv_today, file_name=f"today_plan_{today.strftime('%Y-%m-%d')}.csv", mime="text/csv")

        # PDF export for today
        buffer = BytesIO()
        c = canvas.Canvas(buffer, pagesize=letter)
        c.drawString(100, 750, f"Study Plan for {today.strftime('%Y-%m-%d')}")
        y = 720
        for session in today_sessions:
            c.drawString(100, y, f"{session['topic']} ({session['subject']}) - {session['minutes']} min")
            y -= 20
        c.save()
        buffer.seek(0)
        st.download_button("Download Today's Plan PDF", buffer, file_name=f"today_plan_{today.strftime('%Y-%m-%d')}.pdf", mime="application/pdf")

    # Weekly plan export
    weekly_rows = []
    for d in sorted(st.session_state['plan'].keys()):
        if d >= start_date and d <= end_date:
            sessions = st.session_state['plan'][d]
            for s in sessions:
                weekly_rows.append({"date": d.strftime("%Y-%m-%d"), "topic": s["topic"], "subject": s["subject"], "minutes": s["minutes"]})
    if weekly_rows:
        weekly_df = pd.DataFrame(weekly_rows)
        csv_weekly = weekly_df.to_csv(index=False)
        st.download_button("Download Weekly Plan CSV", csv_weekly, file_name="weekly_plan.csv", mime="text/csv")

        # PDF export for weekly
        buffer_weekly = BytesIO()
        c_weekly = canvas.Canvas(buffer_weekly, pagesize=letter)
        c_weekly.drawString(100, 750, "Weekly Study Plan")
        y = 720
        for row in weekly_rows:
            c_weekly.drawString(100, y, f"{row['date']}: {row['topic']} ({row['subject']}) - {row['minutes']} min")
            y -= 20
            if y < 50:
                c_weekly.showPage()
                y = 750
        c_weekly.save()
        buffer_weekly.seek(0)
        st.download_button("Download Weekly Plan PDF", buffer_weekly, file_name="weekly_plan.pdf", mime="application/pdf")
else:
    st.info("Generate a plan to enable exports.")

# Study Tips & Suggestions
st.header("Study Tips & Suggestions")
with st.expander("Pomodoro Technique Tips"):
    st.write("""
    - **Work for 25 minutes** focused on one task
    - **Take a 5-minute break** to stretch, walk, or relax
    - **After 4 pomodoros**, take a longer 15-30 minute break
    - Use a timer app to stay on track
    - During breaks, avoid screens if possible
    """)

with st.expander("Hard Topic Recommendations"):
    st.write("""
    - Break complex topics into smaller, manageable chunks
    - Use active recall: test yourself instead of re-reading
    - Teach the concept to someone else (or explain it aloud)
    - Create mind maps or diagrams to visualize connections
    - Practice with real examples and applications
    """)

with st.expander("Time Management Tips"):
    st.write("""
    - Prioritize tasks using the Eisenhower Matrix (urgent/important)
    - Use the 2-minute rule: if it takes less than 2 minutes, do it now
    - Batch similar tasks together (e.g., all reading in one session)
    - Set specific, achievable goals for each study session
    - Review your progress weekly and adjust your plan
    """)

# Daily Motivation Message
st.subheader("Daily Motivation")
motivations = [
    "Keep pushing forward! Every small step counts towards your goals.",
    "Remember why you started. Your future self will thank you.",
    "Success is the sum of small efforts repeated day in and day out.",
    "You're capable of amazing things. Believe in yourself!",
    "Learning is a journey, not a destination. Enjoy the process."
]
import random
st.info(random.choice(motivations))

# Progress Tracking
st.header("Progress Tracking")
if 'plan' in st.session_state and st.session_state['plan']:
    st.subheader("Mark Session Progress")
    today = date.today()
    today_sessions = st.session_state['plan'].get(today, [])
    if today_sessions:
        for i, session in enumerate(today_sessions):
            col1, col2, col3, col4 = st.columns([3,1,1,1])
            with col1:
                st.write(f"{session['topic']} ({session['subject']}) - {session['minutes']} min")
            with col2:
                if st.button(f"Done {i}", key=f"done_{i}"):
                    if session['topic'] not in st.session_state['progress']:
                        st.session_state['progress'][session['topic']] = {'status': 'done', 'date': today}
                    st.success(f"Marked {session['topic']} as done!")
            with col3:
                if st.button(f"Skipped {i}", key=f"skip_{i}"):
                    if session['topic'] not in st.session_state['progress']:
                        st.session_state['progress'][session['topic']] = {'status': 'skipped', 'date': today}
                    st.warning(f"Marked {session['topic']} as skipped!")
            with col4:
                if st.button(f"Need More Time {i}", key=f"more_{i}"):
                    if session['topic'] not in st.session_state['progress']:
                        st.session_state['progress'][session['topic']] = {'status': 'need_more_time', 'date': today}
                    st.info(f"Marked {session['topic']} as needing more time!")

    # Progress Summary
    st.subheader("Progress Summary")
    if st.session_state['progress']:
        progress_df = pd.DataFrame([
            {'Topic': k, 'Status': v['status'], 'Date': v['date'].strftime('%Y-%m-%d')}
            for k, v in st.session_state['progress'].items()
        ])
        st.dataframe(progress_df)

        # Completion stats
        total_sessions = sum(len(sessions) for sessions in st.session_state['plan'].values())
        completed = sum(1 for v in st.session_state['progress'].values() if v['status'] == 'done')
        completion_rate = (completed / total_sessions * 100) if total_sessions > 0 else 0
        st.metric("Completion Rate", f"{completion_rate:.1f}%")
    else:
        st.info("No progress marked yet. Complete sessions above to track your progress!")
else:
    st.info("Generate a study plan first to track progress.")

# Reminder System
st.header("Reminder System")
st.write("Get alerts for upcoming sessions, breaks, and daily summaries.")

# Show current reminders
today = date.today()
if 'plan' in st.session_state and st.session_state['plan']:
    upcoming_sessions = []
    for d, sessions in st.session_state['plan'].items():
        if d >= today and d <= today + timedelta(days=1):
            for session in sessions:
                upcoming_sessions.append(f"{d.strftime('%Y-%m-%d')}: {session['topic']} ({session['subject']}) - {session['minutes']} min")

    if upcoming_sessions:
        st.subheader("Upcoming Sessions (Next 24 hours)")
        for session in upcoming_sessions[:5]:  # Show next 5
            st.info(session)

        # Daily summary
        today_sessions = st.session_state['plan'].get(today, [])
        if today_sessions:
            total_today = sum(s['minutes'] for s in today_sessions)
            pomodoros = math.ceil(total_today / (st.session_state['user'].get('pomodoro_min', 25) if 'user' in st.session_state else 25))
            st.subheader("Today's Study Summary")
            st.metric("Sessions Today", len(today_sessions))
            st.metric("Total Minutes", int(total_today))
            st.metric("Pomodoros Needed", pomodoros)

            # Break reminders
            st.subheader("Break Reminders")
            st.info("Remember to take 5-minute breaks between pomodoros and a 15-30 minute break after 4 pomodoros.")
        else:
            st.info("No sessions scheduled for today.")
    else:
        st.info("No upcoming sessions in the next 24 hours.")
else:
    st.info("Generate a study plan to see reminders.")

# AI Chatbot section
st.header("AI Chatbot Assistant")
st.write("Ask questions about your study plan, get personalized advice, or clarify doubts on subjects.")

# Check for API key
has_api_key = api_key or os.getenv("OPENAI_API_KEY")
if not has_api_key:
    st.warning("Please enter your OpenAI API key in the sidebar to enable the chatbot. (Mock responses available for testing)")
else:
    st.success("Chatbot is enabled. You can ask questions now.")

# Initialize conversation history
if 'chat_history' not in st.session_state:
    st.session_state['chat_history'] = []

# Display chat history
for message in st.session_state['chat_history']:
    with st.chat_message(message['role']):
        st.write(message['content'])

# User input
user_input = st.chat_input("Type your message here...", disabled=False)

if user_input:
    # Add user message to history
    st.session_state['chat_history'].append({'role': 'user', 'content': user_input})
    with st.chat_message('user'):
        st.write(user_input)

    # Prepare context for AI
    context = ""
    if 'plan' in st.session_state:
        plan = st.session_state['plan']
        remaining = st.session_state['remaining']
        topics = st.session_state['topics']
        user_data = st.session_state['user']
        context = f"""
        User's study plan details:
        - Topics: {[t['id'] + ' (' + t['subject'] + ')' for t in topics]}
        - Daily slots: {user_data['daily_slots']}
        - Pomodoro: {user_data['pomodoro_min']} min
        - Plan period: {user_data['start_date']} to {user_data['end_date']}
        - Planned sessions: {sum(len(sessions) for sessions in plan.values())}
        - Remaining minutes: {sum(remaining.values())}
        """
    else:
        context = "No study plan generated yet. Please generate a plan first."

    # System prompt
    system_prompt = f"""
    You are a helpful AI study planner assistant. Your role is to:
    - Answer questions about the user's study plan.
    - Provide personalized advice on study schedules, productivity, and time management.
    - Suggest adjustments to the plan if needed.

    Context: {context}

    Respond conversationally and helpfully. Do not provide subject tutoring or answer academic questions.
    """

    # NLP Command Processing
    nlp_command = extract_nlp_command(user_input, st.session_state['user_profile']['subjects'])
    if nlp_command['action']:
        if nlp_command['action'] == 'plan' and nlp_command['subject'] and nlp_command['date']:
            # Create a new topic and plan
            new_topic = {
                'id': f"{nlp_command['subject']}_{len(st.session_state['topics'])+1}",
                'subject': nlp_command['subject'],
                'minutes': nlp_command['time'] or 120,
                'priority': nlp_command['priority'] or 3,
                'due': nlp_command['date'].isoformat()
            }
            st.session_state['topics'].append(new_topic)
            ai_response = f"Added new topic '{new_topic['id']}' for {nlp_command['subject']} with {new_topic['minutes']} minutes due on {nlp_command['date'].strftime('%Y-%m-%d')}. Please regenerate your plan."
        elif nlp_command['action'] == 'add' and nlp_command['subject']:
            new_topic = {
                'id': f"{nlp_command['subject']}_{len(st.session_state['topics'])+1}",
                'subject': nlp_command['subject'],
                'minutes': nlp_command['time'] or 60,
                'priority': nlp_command['priority'] or 3,
                'due': nlp_command['date'].isoformat() if nlp_command['date'] else date.today().isoformat()
            }
            st.session_state['topics'].append(new_topic)
            ai_response = f"Added topic '{new_topic['id']}' for {nlp_command['subject']}."
        elif nlp_command['action'] == 'schedule' and nlp_command['time']:
            # Generate a quick schedule for specified time
            available_time = nlp_command['time']
            today_topics = [t for t in st.session_state['topics'] if t['due_date'] >= date.today()]
            today_topics.sort(key=lambda x: x['priority'], reverse=True)
            schedule = []
            total_time = 0
            for topic in today_topics:
                if total_time + topic['minutes'] <= available_time:
                    schedule.append(topic['id'])
                    total_time += topic['minutes']
                if total_time >= available_time:
                    break
            ai_response = f"For {available_time} minutes today, study: {', '.join(schedule)}. Total time: {total_time} minutes."
        else:
            ai_response = None
    else:
        ai_response = None

    if not ai_response:
        # Mock responses for testing - keyword-based matching
        user_input_lower = user_input.lower().strip()

        if "tree" in user_input_lower and "dsa" in user_input_lower:
            ai_response = "Trees in Data Structures and Algorithms (DSA) are hierarchical data structures consisting of nodes connected by edges. Each tree has a root node, and nodes can have child nodes. Common types include binary trees, binary search trees, AVL trees, and red-black trees. They are used for efficient searching, sorting, and hierarchical data representation."
        elif "binary tree" in user_input_lower:
            ai_response = "A binary tree is a tree data structure where each node has at most two children, referred to as the left child and the right child. It's fundamental in DSA and forms the basis for more complex structures like binary search trees."
        elif "integral" in user_input_lower:
            ai_response = "Integrals in calculus represent the area under a curve. The definite integral ∫_a^b f(x) dx gives the area between the function f(x), the x-axis, and the lines x=a and x=b. Indefinite integrals find antiderivatives. They're used in physics, engineering, and many real-world applications."
        elif "study today" in user_input_lower or "what do i study today" in user_input_lower:
            today_sessions = st.session_state.get('plan', {}).get(date.today(), [])
            if today_sessions:
                # Group by subject and mix subjects
                subject_sessions = {}
                for s in today_sessions:
                    subj = s['subject']
                    if subj not in subject_sessions:
                        subject_sessions[subj] = []
                    subject_sessions[subj].append(s['topic'])

                # Create mixed schedule
                mixed_schedule = []
                max_sessions = max(len(sessions) for sessions in subject_sessions.values())
                for i in range(max_sessions):
                    for subj in subject_sessions:
                        if i < len(subject_sessions[subj]):
                            mixed_schedule.append(f"{subject_sessions[subj][i]} ({subj})")

                ai_response = f"Based on your plan, today you should study: {', '.join(mixed_schedule)}."
            else:
                ai_response = "No sessions scheduled for today."
        elif "how many sessions" in user_input_lower or "sessions do i have" in user_input_lower:
            ai_response = f"You have {sum(len(sessions) for sessions in st.session_state.get('plan', {}).values())} planned sessions in total."
        elif "remaining" in user_input_lower or "what is remaining" in user_input_lower:
            ai_response = f"You have {sum(st.session_state.get('remaining', {}).values())} minutes remaining to study."
        elif "resources" in user_input_lower or "recommend" in user_input_lower:
            # Extract topic and subject from message
            topic = None
            subject = None
            for t in st.session_state.get('topics', []):
                if t['id'].lower() in user_input_lower:
                    topic = t['id']
                    subject = t['subject']
                    break
            if topic and subject:
                resources = get_resource_recommendations(topic, subject)
                ai_response = f"Recommended resources for {topic} ({subject}):\n" + "\n".join(f"- {r}" for r in resources)
            else:
                ai_response = "Please specify a topic for resource recommendations."
        else:
            # Not a mock response, proceed to OpenAI or fallback
            if has_api_key:
                try:
                    if api_key:
                        client = openai.OpenAI(api_key=api_key)
                    else:
                        client = openai.OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
                    response = client.chat.completions.create(
                        model="gpt-3.5-turbo",
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_input}
                        ],
                        max_tokens=500
                    )
                    ai_response = response.choices[0].message.content
                except Exception as e:
                    if "insufficient_quota" in str(e):
                        ai_response = "Sorry, your OpenAI account has exceeded its quota. Please check your billing details on the OpenAI platform or upgrade your plan."
                    else:
                        ai_response = f"Sorry, I couldn't process your request. Error: {str(e)}. Make sure OPENAI_API_KEY is set in the sidebar or environment."
            else:
                ai_response = "I'm sorry, I don't have a predefined answer for that. Please enter your OpenAI API key in the sidebar to get AI-powered responses for other questions."

    # Add AI response to history
    st.session_state['chat_history'].append({'role': 'assistant', 'content': ai_response})
    with st.chat_message('assistant'):
        st.write(ai_response)
