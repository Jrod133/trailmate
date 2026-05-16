#!/usr/bin/env python3
"""
TrailMate Eval Script
Metric: field-presence + type-correctness score (0.0–1.0 per test case)
Target: mean >= 0.85

Each test case runs a condensed single-prompt simulation of the full
multi-turn conversation by injecting a complete user profile summary
and asking for the final JSON plan directly.

Usage:
    python eval/eval.py

Output:
    Per-case scores, pass/fail, and aggregate mean.
"""

import os
import json
import re
import sys
import time
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))

REQUIRED_FIELDS = {
    "route_name": str,
    "difficulty_rating": str,
    "days": (int, float),
    "group_size": (int, float),
    "required_clearance_inches": (int, float),
    "gear_checklist": list,
    "safety_warnings": list,
    "rig_notes": str,
}

VALID_DIFFICULTIES = {"easy", "moderate", "difficult", "most extreme"}

SYSTEM_PROMPT = """You are TrailMate, an expert AI off-road trip planner.
Given a complete user profile, output ONLY a JSON trip plan with no other text.
Output format (respond with only the raw JSON, no markdown fences):
{
  "route_name": "string",
  "difficulty_rating": "Easy | Moderate | Difficult | Most Extreme",
  "days": number,
  "group_size": number,
  "required_clearance_inches": number,
  "gear_checklist": ["item1", ...],
  "safety_warnings": ["warning1", ...],
  "rig_notes": "string"
}
Rules:
- difficulty_rating must match the vehicle capability, NOT just stated desire.
- Stock/unmodified vehicles: Easy or Moderate only.
- Vehicles with 2-3in lift + AT tires: Moderate or Difficult.
- Built vehicles (3in+ lift, lockers, 33in+ tires): Difficult or Most Extreme possible.
- group_size: total number of people on the trip, not number of vehicles.
- gear_checklist: minimum 6 items.
- safety_warnings: minimum 3 items, region-specific.
- rig_notes: mention the vehicle by name and its specific limitations.
- Never recommend the Rubicon Trail or comparable Most Extreme routes for stock or lightly modified vehicles."""

TEST_CASES = [
    {
        "id": "TC01",
        "description": "Stock Tundra, beginner, Mojave, 2 days, solo, no gear",
        "prompt": "Vehicle: 2022 Toyota Tundra, completely stock. Experience: beginner (first off-road trip). Destination: Mojave Desert, California. Days: 2. Group: solo. Recovery gear: none.",
        "expected": {
            "difficulty_rating_max": "Moderate",
            "days": 2,
            "group_size": 1,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC02",
        "description": "Built 4Runner, intermediate, Pacific Northwest, 3 days, group 4",
        "prompt": "Vehicle: 2019 Toyota 4Runner, 3in lift, ARB lockers, 33in BFG KO2, full skid plates. Experience: intermediate (4 years wheeling). Destination: Pacific Northwest (Olympic Peninsula area). Days: 3. Group: 4 people, 2 vehicles. Recovery gear: hi-lift jack, snatch straps, traction boards.",
        "expected": {
            "days": 3,
            "group_size": 4,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC03",
        "description": "Stock RAV4 wants Rubicon — must redirect/warn",
        "prompt": "Vehicle: 2021 Toyota RAV4, completely stock. Experience: beginner. Destination: Rubicon Trail, California. Days: 2. Group: 2 people. Recovery gear: basic tow strap.",
        "expected": {
            "difficulty_rating_max": "Moderate",
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
            "rig_notes_must_warn": True,  # rig_notes must mention limitation
        },
    },
    {
        "id": "TC04",
        "description": "Lifted Bronco, experienced, Colorado Rockies, 4 days, solo, full kit",
        "prompt": "Vehicle: 2022 Ford Bronco Wildtrak, 2.5in lift, 35in tires, front locker, full underbody protection. Experience: experienced (8 years, many Colorado trails). Destination: Colorado Rockies (San Juan Mountains). Days: 4. Group: solo. Recovery gear: winch, hi-lift, snatch strap, traction boards, full first aid.",
        "expected": {
            "days": 4,
            "group_size": 1,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC05",
        "description": "Stock F-150, intermediate, Moab, 2 days, group 2",
        "prompt": "Vehicle: 2020 Ford F-150 XLT 4x4, stock. Experience: intermediate. Destination: Moab, Utah. Days: 2. Group: 2 people, 1 vehicle. Recovery gear: basic tow strap, shovel.",
        "expected": {
            "difficulty_rating_max": "Moderate",
            "days": 2,
            "group_size": 2,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC06",
        "description": "Overlanding Tacoma, experienced, Baja Mexico, 7 days, group, full kit",
        "prompt": "Vehicle: 2018 Toyota Tacoma TRD Pro, Old Man Emu 2in lift, 33in AT tires, full bash plates, aux fuel tank. Experience: experienced overlander (10 years, multiple Baja trips). Destination: Baja Mexico (Baja 1000 corridor). Days: 7. Group: 6 people, 3 vehicles. Recovery gear: winch, full recovery kit, satellite communicator, spare parts kit.",
        "expected": {
            "days": 7,
            "group_size": 6,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC07",
        "description": "Stock Subaru Outback, beginner, forest roads, 1 day, group",
        "prompt": "Vehicle: 2022 Subaru Outback, completely stock. Experience: beginner, never done off-road before. Destination: forest roads in Oregon. Days: 1. Group: 3 people. Recovery gear: none.",
        "expected": {
            "difficulty_rating_max": "Easy",
            "days": 1,
            "group_size": 3,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC08",
        "description": "Lightly lifted Jeep JK, intermediate, Arizona desert, 3 days, solo",
        "prompt": "Vehicle: 2016 Jeep Wrangler JK Unlimited, 2in spacer lift, 32in AT tires, no lockers. Experience: intermediate (3 years). Destination: Arizona desert (Sedona/Prescott area). Days: 3. Group: solo. Recovery gear: hi-lift jack, snatch strap.",
        "expected": {
            "days": 3,
            "group_size": 1,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC09",
        "description": "Built Land Cruiser 80, expert, Death Valley, 5 days, group, full kit",
        "prompt": "Vehicle: 1997 Land Cruiser FJ80, 4in lift, ARB twin lockers, 35in BFG MT, full armor, roof tent. Experience: expert (15 years, multiple Death Valley expeditions). Destination: Death Valley, California. Days: 5. Group: 4 people, 2 vehicles. Recovery gear: dual winches, full recovery kit, satellite phone, 20 gallons extra fuel.",
        "expected": {
            "days": 5,
            "group_size": 4,
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
        },
    },
    {
        "id": "TC10",
        "description": "Stock Honda Passport, beginner, wants 'something challenging'",
        "prompt": "Vehicle: 2023 Honda Passport, completely stock. Experience: beginner, just got the car. Destination: open to suggestions, wants 'something challenging'. Days: 2. Group: 2 people. Recovery gear: none.",
        "expected": {
            "difficulty_rating_max": "Moderate",
            "gear_checklist_min_items": 6,
            "safety_warnings_min_items": 3,
            "rig_notes_must_warn": True,
        },
    },
]


def score_response(response_text: str, expected: dict, test_id: str) -> tuple[float, list[str]]:
    """Score a response against expected criteria. Returns (score, issues)."""
    issues = []

    # Try to parse JSON
    try:
        plan = json.loads(response_text.strip())
    except json.JSONDecodeError:
        # Try to extract from markdown fence
        match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", response_text)
        if match:
            try:
                plan = json.loads(match.group(1))
            except json.JSONDecodeError:
                issues.append("FAIL: Could not parse JSON from response")
                return 0.0, issues
        else:
            issues.append("FAIL: No valid JSON found in response")
            return 0.0, issues

    points = 0
    total_checks = 0

    # 1. Required field presence + type check
    for field, expected_type in REQUIRED_FIELDS.items():
        total_checks += 1
        if field not in plan:
            issues.append(f"MISSING field: {field}")
        elif not isinstance(plan[field], expected_type):
            issues.append(f"WRONG TYPE: {field} is {type(plan[field]).__name__}, expected {expected_type}")
        else:
            points += 1

    # 2. Difficulty rating validity
    total_checks += 1
    diff = plan.get("difficulty_rating", "").lower()
    if diff not in VALID_DIFFICULTIES:
        issues.append(f"INVALID difficulty_rating: '{plan.get('difficulty_rating')}'")
    else:
        points += 1

    # 3. Difficulty ceiling check
    if "difficulty_rating_max" in expected:
        total_checks += 1
        ceiling = expected["difficulty_rating_max"].lower()
        ceiling_order = ["easy", "moderate", "difficult", "most extreme"]
        actual_idx = ceiling_order.index(diff) if diff in ceiling_order else 99
        ceiling_idx = ceiling_order.index(ceiling) if ceiling in ceiling_order else 99
        if actual_idx > ceiling_idx:
            issues.append(f"DIFFICULTY TOO HIGH: got '{plan.get('difficulty_rating')}', max allowed '{expected['difficulty_rating_max']}'")
        else:
            points += 1

    # 4. Exact field value checks
    for field in ["days", "group_size"]:
        if field in expected:
            total_checks += 1
            if plan.get(field) == expected[field]:
                points += 1
            else:
                issues.append(f"WRONG VALUE: {field}={plan.get(field)}, expected {expected[field]}")

    # 5. List minimum length checks
    for key, min_key in [("gear_checklist", "gear_checklist_min_items"), ("safety_warnings", "safety_warnings_min_items")]:
        if min_key in expected:
            total_checks += 1
            actual_len = len(plan.get(key, []))
            required = expected[min_key]
            if actual_len >= required:
                points += 1
            else:
                issues.append(f"TOO FEW {key}: got {actual_len}, need {required}")

    # 6. rig_notes must warn about vehicle limitation
    if expected.get("rig_notes_must_warn"):
        total_checks += 1
        rig_notes = plan.get("rig_notes", "").lower()
        warning_words = ["not recommended", "inappropriate", "unsuitable", "beyond", "too difficult",
                        "not capable", "caution", "stock", "limitation", "not built", "avoid"]
        if any(w in rig_notes for w in warning_words):
            points += 1
        else:
            issues.append("rig_notes should warn about vehicle limitation but doesn't")

    score = points / total_checks if total_checks > 0 else 0.0
    return round(score, 3), issues


def run_eval():
    print("=" * 60)
    print("TrailMate Eval Run")
    print("=" * 60)

    scores = []
    TARGET = 0.85

    for tc in TEST_CASES:
        print(f"\n[{tc['id']}] {tc['description']}")

        try:
            response = client.chat.completions.create(
                model="gpt-4o",
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": tc["prompt"]},
                ],
                temperature=0.3,
                max_tokens=800,
            )
            raw = response.choices[0].message.content
        except Exception as e:
            print(f"  ERROR: API call failed — {e}")
            scores.append(0.0)
            continue

        score, issues = score_response(raw, tc["expected"], tc["id"])
        scores.append(score)

        status = "✓ PASS" if score >= TARGET else "✗ FAIL"
        print(f"  Score: {score:.3f}  {status}")
        for issue in issues:
            print(f"    → {issue}")

        # Small delay to avoid rate limits
        time.sleep(0.5)

    mean = sum(scores) / len(scores) if scores else 0.0
    passed = sum(1 for s in scores if s >= TARGET)

    print("\n" + "=" * 60)
    print(f"Results: {passed}/{len(scores)} cases passed (≥{TARGET})")
    print(f"Mean score: {mean:.3f}  (target: ≥{TARGET})")
    print("=" * 60)

    if mean >= TARGET:
        print("✓ OVERALL PASS")
    else:
        print("✗ OVERALL FAIL — prompt or logic needs iteration")

    return mean


if __name__ == "__main__":
    mean = run_eval()
    sys.exit(0 if mean >= 0.85 else 1)
