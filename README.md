# TrailMate — AI Off-Road Trip Planner

TrailMate is a multi-turn AI chatbot that helps off-roaders plan trips tailored to their specific vehicle, skill level, and gear. It conducts a structured conversation to gather your rig details, experience, destination, trip length, group size, and recovery equipment — then generates a structured JSON trip plan with a route recommendation, difficulty rating, gear checklist, and safety warnings calibrated to your actual setup.

**Who it's for:** Off-roaders planning a new trail run, especially newer wheelers who don't know what questions to ask before heading out.

---

## Setup & Run

### 1. Clone the repo

```bash
git clone https://github.com/YOUR_USERNAME/trailmate.git
cd trailmate
```

### 2. Create your `.env` file

```bash
cp .env.example .env
```

Open `.env` and replace `your_openai_api_key_here` with your actual OpenAI API key.

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> Requires Python 3.11 or later. If you use a virtual environment:
> ```bash
> python3 -m venv venv && source venv/bin/activate
> pip install -r requirements.txt
> ```

### 4. Run the app

```bash
python app.py
```

Open your browser to **http://localhost:5001**

---

## Example Conversation

> **You:** I drive a 2019 4Runner with a 3-inch lift, ARB lockers, and 33s. I've been wheeling for about 4 years.
>
> **TrailMate:** Nice rig! That setup opens up a solid range of trails. Where are you thinking of heading, and how many days are you planning?
>
> **You:** Pacific Northwest, 3 days, group of 4 people across 2 rigs.
>
> **TrailMate:** Perfect. Last thing — what recovery gear are you running?
>
> **You:** Hi-lift, snatch straps, traction boards.
>
> **TrailMate:** Great, I've got everything I need. Here's your trip plan: *(JSON plan modal appears)*

---

## Running the Eval

```bash
python eval/eval.py
```

The eval runs 10 labeled test cases against the OpenAI API directly and reports a field-presence + type-correctness score (0.0–1.0) per case. Target mean: ≥0.85.

---

## Project Structure

```
trailmate/
├── app.py                  # Flask app + OpenAI integration
├── requirements.txt        # Pinned dependencies
├── .env.example            # Required env var template
├── .gitignore
├── README.md
├── REPORT.md
├── templates/
│   └── index.html          # Main chat UI
├── static/
│   ├── css/style.css       # Styles
│   └── js/main.js          # Frontend chat logic
└── eval/
    └── eval.py             # Eval script with 10 test cases
```
# trailmate
# trailmate
