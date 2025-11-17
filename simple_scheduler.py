# simple_scheduler.py
from datetime import datetime, timedelta, date
import math
from collections import defaultdict

# ---------- Example default topics (can be overwritten by UI) ----------
sample_topics = [
    {"id":"Math_Integrals", "subject":"Math", "minutes":300, "priority":5, "due":"2025-12-10"},
    {"id":"DBMS_ER", "subject":"DBMS", "minutes":180, "priority":4, "due":"2025-11-30"},
    {"id":"DSA_Trees", "subject":"DSA", "minutes":240, "priority":5, "due":"2025-12-05"},
]

def parse_topics(topics):
    parsed = []
    for t in topics:
        tt = t.copy()
        # id fallback
        if "id" not in tt:
            tt["id"] = f"{tt.get('subject','Topic')}_{len(parsed)+1}"
        # ensure ints
        tt["minutes"] = int(tt["minutes"])
        tt["priority"] = int(tt.get("priority",3))
        if isinstance(tt.get("due"), str):
            tt["due_date"] = datetime.fromisoformat(tt["due"]).date()
        elif isinstance(tt.get("due"), date):
            tt["due_date"] = tt["due"]
        else:
            tt["due_date"] = date.today() + timedelta(days=30)
        parsed.append(tt)
    return parsed

def days_left(date_, ref):
    return max((date_ - ref).days, 0)

def urgency_score(topic, today):
    dleft = days_left(topic["due_date"], today)
    # urgency: higher if due soon, scaled by priority
    return topic["priority"] * (1 + 5/(1 + dleft + 1))

def build_plan(user, topics, progress=None):
    """
    user: dict {
       'daily_slots': {0:3,1:3,...},  # hours per weekday 0=Mon
       'pomodoro_min': 25,
       'start_date': date,
       'end_date': date
    }
    topics: list of dicts with fields id, subject, minutes, priority, due_date
    progress: dict(topic_id -> {'status': 'done'/'skipped'/'need_more_time', 'date': date})
    returns: plan dict(date -> list of sessions), remaining dict(topic_id -> minutes)
    """
    plan = defaultdict(list)
    today = user["start_date"]
    end = user["end_date"]
    pom = int(user.get("pomodoro_min",25))
    # clone remaining, adjust based on progress
    remaining = {t["id"]: t["minutes"] for t in topics}
    if progress:
        for tid, p in progress.items():
            if p['status'] == 'done':
                remaining[tid] = 0
            elif p['status'] == 'need_more_time':
                remaining[tid] += pom  # add extra time
    meta = {t["id"]: t for t in topics}

    cur = today
    while cur <= end:
        weekday = cur.weekday()
        available_hours = user["daily_slots"].get(weekday, 0)
        available_minutes = int(available_hours * 60)
        remaining_minutes_today = available_minutes
        # topics eligible (not finished and not past due)
        queue = sorted(
            [tid for tid,m in remaining.items() if m>0 and meta[tid]["due_date"]>=cur],
            key=lambda tid: -urgency_score(meta[tid], cur)
        )
        # assign pomodoros until no time or no topics
        while remaining_minutes_today >= pom and queue:
            tid = queue[0]
            minutes = min(remaining[tid], pom)
            plan[cur].append({"topic": tid, "subject": meta[tid]["subject"], "minutes": minutes})
            remaining[tid] -= minutes
            remaining_minutes_today -= minutes
            # rebuild queue
            queue = sorted(
                [tid for tid,m in remaining.items() if m>0 and meta[tid]["due_date"]>=cur],
                key=lambda tid: -urgency_score(meta[tid], cur)
            )
        cur = cur + timedelta(days=1)

    return plan, remaining

def get_smart_recommendations(plan, progress, topics, user_profile):
    """
    Returns smart recommendations based on plan, progress, and profile
    """
    recommendations = []

    # Next topic recommendation
    today = date.today()
    today_sessions = plan.get(today, [])
    if today_sessions:
        next_topic = today_sessions[0]['topic']
        recommendations.append(f"Next topic to study: {next_topic}")

    # Lagging subjects
    subject_times = {}
    for d, sessions in plan.items():
        for s in sessions:
            subj = s['subject']
            subject_times[subj] = subject_times.get(subj, 0) + s['minutes']

    if subject_times:
        total_time = sum(subject_times.values())
        lagging = [subj for subj, time in subject_times.items() if time < total_time / len(subject_times)]
        if lagging:
            recommendations.append(f"Lagging subjects needing more focus: {', '.join(lagging)}")

    # Exam focus
    if user_profile.get('exam_dates'):
        upcoming_exams = [(subj, exam_date) for subj, exam_date in user_profile['exam_dates'].items() if exam_date >= today]
        if upcoming_exams:
            next_exam = min(upcoming_exams, key=lambda x: x[1])
            recommendations.append(f"Focus on {next_exam[0]} exam coming up on {next_exam[1].strftime('%Y-%m-%d')}")

    return recommendations

def get_analytics(plan, progress, topics):
    """
    Returns analytics data
    """
    analytics = {
        'total_hours_studied': 0,
        'time_per_subject': {},
        'hardest_topics': [],
        'accuracy': 0.0
    }

    # Total hours studied
    completed_sessions = [p for p in progress.values() if p['status'] == 'done']
    analytics['total_hours_studied'] = len(completed_sessions) * 25 / 60  # assuming 25 min sessions

    # Time per subject
    for d, sessions in plan.items():
        for s in sessions:
            subj = s['subject']
            analytics['time_per_subject'][subj] = analytics['time_per_subject'].get(subj, 0) + s['minutes']

    # Hardest topics (based on skipped or need_more_time)
    hard_topics = [tid for tid, p in progress.items() if p['status'] in ['skipped', 'need_more_time']]
    analytics['hardest_topics'] = hard_topics

    # Accuracy (planned vs completed)
    total_planned = sum(len(sessions) for sessions in plan.values())
    completed_count = len(completed_sessions)
    analytics['accuracy'] = (completed_count / total_planned * 100) if total_planned > 0 else 0

    return analytics

def spaced_repetition_schedule(completed_topics, today):
    """
    Implements SM-2 algorithm for spaced repetition
    Returns review dates for completed topics
    """
    reviews = {}
    for tid, p in completed_topics.items():
        if p['status'] == 'done':
            days_since = (today - p['date']).days
            # SM-2 intervals: 1, 3, 7, 14, 30 days
            intervals = [1, 3, 7, 14, 30]
            for interval in intervals:
                if days_since >= interval:
                    review_date = today + timedelta(days=interval)
                    if review_date not in reviews:
                        reviews[review_date] = []
                    reviews[review_date].append(tid)
    return reviews

def extract_nlp_command(user_input, subjects):
    """
    Extract subject, time, priority, date from natural language commands
    """
    import re
    command = {
        'action': None,
        'subject': None,
        'time': None,
        'priority': None,
        'date': None
    }

    # Action detection
    if 'plan' in user_input.lower() or 'schedule' in user_input.lower():
        command['action'] = 'plan'
    elif 'add' in user_input.lower():
        command['action'] = 'add'
    elif 'give me' in user_input.lower() or 'schedule' in user_input.lower():
        command['action'] = 'schedule'

    # Subject extraction
    for subj in subjects:
        if subj.lower() in user_input.lower():
            command['subject'] = subj
            break

    # Time extraction (e.g., "2 hours", "120 minutes")
    time_match = re.search(r'(\d+)\s*(hour|hr|minute|min)', user_input.lower())
    if time_match:
        num = int(time_match.group(1))
        unit = time_match.group(2)
        if 'hour' in unit or 'hr' in unit:
            command['time'] = num * 60
        else:
            command['time'] = num

    # Date extraction (e.g., "in 6 days", "exam in 6 days")
    date_match = re.search(r'in\s+(\d+)\s+days?', user_input.lower())
    if date_match:
        days = int(date_match.group(1))
        command['date'] = date.today() + timedelta(days=days)

    # Priority (if mentioned)
    if 'high' in user_input.lower() or 'important' in user_input.lower():
        command['priority'] = 5
    elif 'medium' in user_input.lower():
        command['priority'] = 3
    elif 'low' in user_input.lower():
        command['priority'] = 1

    return command

def get_resource_recommendations(topic, subject):
    """
    Returns resource recommendations based on topic and subject
    """
    resources = {
        'DSA': {
            'Trees': [
                "YouTube: Abdul Bari - Data Structures",
                "GeeksforGeeks: Tree Data Structure",
                "LeetCode: Tree problems",
                "MIT OCW: Introduction to Algorithms"
            ]
        },
        'Math': {
            'Integrals': [
                "Khan Academy: Integral Calculus",
                "YouTube: 3Blue1Brown - Calculus",
                "Wolfram Alpha: Integration tools",
                "Paul's Online Notes: Calculus"
            ]
        },
        'DBMS': {
            'ER': [
                "YouTube: Gate Smashers - DBMS",
                "GeeksforGeeks: ER Model",
                "Database System Concepts book",
                "SQLZoo: Practice queries"
            ]
        }
    }

    if subject in resources and topic in resources[subject]:
        return resources[subject][topic]
    else:
        return ["General resources: Khan Academy, Coursera, YouTube tutorials"]

# Helper to pretty-print small plan
def print_plan(plan, days=14):
    items = sorted(plan.items())
    for i, (d,sessions) in enumerate(items):
        if i >= days: break
        total = sum(s["minutes"] for s in sessions)
        print(f"{d} — {total} min — {len(sessions)} sessions")
        for s in sessions:
            print("   ", s)
    print()

if __name__ == "__main__":
    # quick smoke test for local run
    user = {
        "daily_slots": {0:3,1:3,2:3,3:3,4:4,5:5,6:2},
        "pomodoro_min": 25,
        "start_date": date.today(),
        "end_date": date.today() + timedelta(days=21)
    }
    topics = parse_topics(sample_topics)
    plan, rem = build_plan(user, topics)
    print_plan(plan, days=14)
    print("Remaining:", rem)
