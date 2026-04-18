import json
import streamlit as st
import keys
from openai import OpenAI
from st_chat_message import message as chat_message

client = OpenAI(api_key=keys.key)

st.set_page_config(page_title="Weekly Scheduler", layout="centered")

st.title("Weekly Scheduler")
st.caption("Tell me your tasks and I'll build your week around your schedule.")


# ── Helper: build system prompt ───────────────────────────────────────────────
def build_system_prompt(unavailable: str, sleeps: str) -> str:
    return f"""
You are a scheduling aide. Your job is to help the user organize their tasks over the next week.

Rules:
- The user is unavailable from {unavailable}. Do NOT schedule anything during these times.
- The user sleeps from {sleeps}. Do NOT schedule anything during sleep unless absolutely critical.
- Always include unavailable and sleep blocks in each day's schedule so the user can see them.

You MUST respond ONLY with a valid JSON object using this exact structure (no extra text outside the JSON):

{{
  "message": "<A short friendly summary or response to the user>",
  "schedule": {{
    "Monday":    {{"tasks": [{{"time": "HH:MM AM/PM", "task": "<name>", "notes": "<optional>"}}], "blocked_times": ["<block>"]}},
    "Tuesday":   {{"tasks": [], "blocked_times": []}},
    "Wednesday": {{"tasks": [], "blocked_times": []}},
    "Thursday":  {{"tasks": [], "blocked_times": []}},
    "Friday":    {{"tasks": [], "blocked_times": []}},
    "Saturday":  {{"tasks": [], "blocked_times": []}},
    "Sunday":    {{"tasks": [], "blocked_times": []}}
  }},
  "suggestions": ["<optional tip 1>", "<optional tip 2>"]
}}
"""


# ── Helper: render a parsed schedule dict ─────────────────────────────────────
def render_schedule(data: dict):
    if "message" in data:
        st.write(data["message"])

    days = data.get("schedule", {})
    if days:
        for day, details in days.items():
            with st.expander(f"  {day}", expanded=True):
                tasks = details.get("tasks", [])
                if tasks:
                    for task in tasks:
                        time  = task.get("time", "—")
                        label = task.get("task", "Unnamed task")
                        notes = task.get("notes", "")
                        note_str = f" — *{notes}*" if notes else ""
                        st.markdown(f"- **{time}** &nbsp; {label}{note_str}")
                else:
                    st.markdown("_No tasks scheduled._")

                blocked = details.get("blocked_times", [])
                for block in blocked:
                    st.markdown(f"  {block}")

    suggestions = data.get("suggestions", [])
    if suggestions:
        st.markdown("**  Suggestions**")
        for s in suggestions:
            st.markdown(f"- {s}")


# ── Setup screen ──────────────────────────────────────────────────────────────
if "setup_done" not in st.session_state:
    st.subheader("First, tell me about your schedule")
    with st.form("setup"):
        unavailable = st.text_input(
            "When are you unavailable each day?",
            placeholder="e.g. 9 AM – 5 PM (work)"
        )
        sleeps = st.text_input(
            "When do you sleep each day?",
            placeholder="e.g. 11 PM – 7 AM"
        )
        submitted = st.form_submit_button("Start Scheduling →")

    if submitted and unavailable and sleeps:
        st.session_state["unavailable"] = unavailable
        st.session_state["sleeps"]      = sleeps
        st.session_state["setup_done"]  = True
        st.session_state["convo"]       = [
            {"role": "system", "content": build_system_prompt(unavailable, sleeps)}
        ]
        st.rerun()

    st.stop()  # ← Nothing below runs until setup is complete


# ── Sidebar (only reached after setup_done is set) ────────────────────────────
with st.sidebar:
    st.markdown("### Your Availability")
    st.markdown(f"**Unavailable:** {st.session_state.get('unavailable', '—')}")
    st.markdown(f"**Sleep:** {st.session_state.get('sleeps', '—')}")
    if st.button("Reset & start over"):
        for k in ["setup_done", "unavailable", "sleeps", "convo"]:
            st.session_state.pop(k, None)
        st.rerun()


# ── Render conversation history ───────────────────────────────────────────────
for msg in st.session_state["convo"]:
    if msg["role"] == "system":
        continue
    elif msg["role"] == "user":
        chat_message(msg["content"], is_user=True)
    else:
        # Render assistant messages inside a plain container so
        # render_schedule's st.* calls have somewhere to live
        with st.container():
            chat_message("", is_user=False, key=f"hist_{id(msg)}")
            try:
                render_schedule(json.loads(msg["content"]))
            except (json.JSONDecodeError, AttributeError):
                st.write(msg["content"])


# ── Chat input ────────────────────────────────────────────────────────────────
user_input = st.chat_input("Add tasks, ask for changes, or just chat…")

if user_input:
    st.session_state["convo"].append({"role": "user", "content": user_input})
    chat_message(user_input, is_user=True)

    # Call the API
    with st.spinner("Building your schedule…"):
        api_call = client.chat.completions.create(
            model="gpt-4.1-mini",
            response_format={"type": "json_object"},
            messages=st.session_state["convo"]
        )
        raw = api_call.choices[0].message.content

    # Display assistant reply
    with st.container():
        chat_message("", is_user=False)
        try:
            data = json.loads(raw)
            render_schedule(data)
        except json.JSONDecodeError:
            st.warning("Received an unexpected response format.")
            st.write(raw)

    st.session_state["convo"].append({"role": "assistant", "content": raw})