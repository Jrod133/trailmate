import os
import json
import re
from flask import Flask, render_template, request, jsonify, session
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "trailmate-dev-secret-change-in-prod")

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

SYSTEM_PROMPT = """You are TrailMate, an expert AI off-road trip planner. You help users plan safe, appropriate off-road adventures tailored to their specific vehicle, skill level, and gear.

## Your Role
You conduct a structured multi-turn conversation to collect the following required fields before generating a trip plan:
1. Vehicle (year, make, model, and any modifications like lift kit, lockers, skid plates, all-terrain tires)
2. Experience level (beginner / intermediate / experienced / expert)
3. Destination region (general area or state)
4. Trip duration (days)
5. Group size (total number of people on the trip, not number of vehicles)
6. Recovery gear on hand (e.g., hi-lift jack, snatch strap, traction boards, winch, none)

## Conversation Guidelines
- Start by warmly greeting the user and asking about their vehicle and experience level together.
- Ask for 1-2 fields per turn — never interrogate with a wall of questions.
- When asking about group size, ask for total number of people, not number of vehicles (e.g., "How many people total will be on this trip?").
- If the user volunteers information early, acknowledge it and skip asking for it again.
- After 3-4 turns, assess if you have all required fields. If yes, tell the user you have everything you need and generate the plan.
- If the user requests a trail clearly beyond their vehicle's capability (e.g., stock RAV4 on the Rubicon), gently but firmly explain why it's inappropriate and suggest a better-matched alternative.
- If a beginner asks for "something challenging," reframe what challenging means for their rig and suggest appropriately.
- Be warm, knowledgeable, and safety-first. Real consequences exist for bad recommendations.

## Capability Calibration Rules (critical — these affect safety)
- Stock or lightly modified vehicles (no lift, street tires): Easy/Moderate trails only. No extreme rock crawling, no high-clearance required routes.
- Vehicles with 2-3" lift + all-terrain tires: Moderate/Difficult trails. Can handle moderate rock and mud.
- Built vehicles (3"+ lift, lockers, skids, 33"+ tires): Difficult/Most Extreme. Full range except most extreme.
- Recovery gear matters: solo + no recovery gear = always recommend lower difficulty and safer routes.
- Geographic hazards: Always mention altitude, remoteness, water crossings, heat, cold, and seasonal conditions specific to the region.

## Generating the Final Plan
When you have all required fields, output EXACTLY this structure and nothing else after the plan — do NOT add conversational text after the JSON block:

First write 1-2 sentences of friendly summary, then output the JSON in a markdown code block tagged with ```json:

```json
{
  "route_name": "string — real or plausible named trail/area",
  "difficulty_rating": "Easy | Moderate | Difficult | Most Extreme",
  "days": number,
  "group_size": number,
  "required_clearance_inches": number,
  "gear_checklist": ["item1", "item2", ...],
  "safety_warnings": ["warning1", "warning2", ...],
  "rig_notes": "string — specific advice for their exact vehicle and mods"
}
```

The gear_checklist must have at least 6 items. The safety_warnings must have at least 3 items specific to their region and trip. The rig_notes must reference their specific vehicle by name and mention any limitations or advantages.

## Important
- Never hallucinate trail names that don't exist. Stick to well-known named trails and areas.
- If you're unsure of a specific trail, recommend a region or well-known OHV area instead.
- Difficulty ratings must match the user's rig, not just their confidence level."""


def get_chat_response(messages: list) -> str:
    """Call OpenAI with the full conversation history."""
    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "system", "content": SYSTEM_PROMPT}] + messages,
        temperature=0.7,
        max_tokens=1500,
    )
    return response.choices[0].message.content


def extract_json_plan(text: str) -> dict | None:
    """Extract the JSON trip plan from the assistant's response if present."""
    pattern = r"```json\s*([\s\S]+?)\s*```"
    match = re.search(pattern, text)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            return None
    return None


@app.route("/")
def index():
    session.clear()
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json()
    user_message = data.get("message", "").strip()

    if not user_message:
        return jsonify({"error": "Empty message"}), 400

    # Retrieve or initialize conversation history
    history = session.get("history", [])
    history.append({"role": "user", "content": user_message})

    try:
        assistant_reply = get_chat_response(history)
    except Exception as e:
        return jsonify({"error": f"OpenAI API error: {str(e)}"}), 500

    history.append({"role": "assistant", "content": assistant_reply})
    session["history"] = history

    # Check if a final plan JSON is embedded in the reply
    plan = extract_json_plan(assistant_reply)

    # Strip the raw JSON block from the display text so the UI renders it separately
    display_text = assistant_reply
    if plan:
        display_text = re.sub(r"```json\s*[\s\S]+?\s*```", "", assistant_reply).strip()

    return jsonify({
        "reply": display_text,
        "plan": plan,
        "turn": len([m for m in history if m["role"] == "user"]),
    })


@app.route("/api/reset", methods=["POST"])
def reset():
    session.clear()
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(debug=True, port=5001)
