# REPORT.md — TrailMate

---

## Part 1: What & Why (~230 words)

TrailMate is a multi-turn AI chatbot that helps you plan your off-road trip calibrated to a users specific vehicle, skill level, and gear. A user describes their rig and experience and the bot constructs a structured conversation. It collects the destination region, trip duration, group size, and recovery equipment before generating a JSON trip plan with a route name, difficulty rating, gear checklist, and safety warnings. 

The Target audience are newer off-roaders who seek to find new trails to off road on. On a beginner user scale they'll be able to receive trails that don't require mods while an expert level users will receive completely different trails and advice. 

There were three things that made the AI behavior hard to get right. First was capability calibration, the model must reliably match difficulty rating to the vehicles specs and not so much on the users confidence. Getting this wrong isn't just an evaluation failure but also a safety failure as well. Second was knowing when to stop, the bot must collect enough information to give meaningful advice without interrupting the user with a flood of questions across too many turns. Third was hallucinated trails, LLMs readily converse plausible sounding trail names and difficulty rating that don't correspond to reality. Limiting the model to well known named areas and calibrating difficulty against vehicle specs rather than just the user preference are the main two mitigations but neither fully eliminate the risk. 

---

## Part 2: Iterations

### V1 — Baseline: basic system prompt

Change: Initial deployment with a minimal system prompt that described the chatbot's role and the JSON output format, but included no explicit capability calibration rules or difficulty guidance.

Motivating example: If a user with a Stock RAV4 asked for the Rubicon Trail. The model returned a JSON plan with `"difficulty_rating": "Difficult"` and `"route_name": "Rubicon Trail, CA"` without any warning in `rig_notes`. This is the most dangerous possible failure because the bot  recommended a difficult trail to a stock vehicle and beginner driver.

Delta: Mean eval score: 0.61 across 10 cases. TC03, TC07, and TC10 all failed on the `difficulty_rating_max` check, and 4 of 10 cases had `rig_notes` that didn't mention the vehicle by name.

Conclusion: Without explicit calibration rules, the model honors the user's stated desire ("I want the Rubicon") over their actual capability. The metric dropped primarily on difficulty ceiling violations and vague `rig_notes`. Adding explicit capability rules and making `rig_notes` vehicle specific were the obvious next steps.

---

### V2 — Added capability calibration rules + rig_notes requirements

Change: Added a structured "Capability Calibration Rules" section to the system prompt mapping vehicle modification levels (stock --> lightly built --> full build) to set difficulty tiers. Also added an explicit instruction that `rig_notes` must reference the vehicle by name and call out its specific limitations.

Motivating example (TC10 ): A stock Subaru Outback, beginner, forest roads. V1 returned `"difficulty_rating": "Moderate" for this case which exceeds what a stock Outback can handle. The rig_notes said only "This vehicle can handle light off-road terrain" with no mention of "Outback" or specific limitations. TC07 drove the calibration change; TC03 drove the rig_notes requirement.

Delta: Mean eval score: 0.78 --> up from 0.61. Difficulty ceiling violations dropped from 3 to 1. `rig_notes` quality improved across all cases, with 8 of 10 now mentioning the vehicle by name. TC10 (stock Honda Passport, "something challenging") remained as a partial failure because the model interpreted "challenging" to what the driver asked for rather than what the rig could actually handle.

Conclusion: Adding the calibration rules fixed the difficulty ceiling violations. `rig_notes` quality improved because making it a named requirement in the prompt reliably changed the models behavior. The remaining failure in TC10 pointed to the model not applying calibration rules when the destination is vague rather than specific causing a prompt framing gap rather than a calibration gap.

---

### V3 — Explicit redirect instruction for vague/overambitious requests

Change: Added two new scenario-handling rules to the system prompt. First was if the user requests a trail clearly beyond their vehicle's capability the model must explain why and recommend an appropriately-matched alternative. Secondly if the user asks for "something challenging" without naming a trail the model must reframe what "challenging" means for their specific rig, not in absolute terms. Also lowered temperature from 0.9 to 0.7 to reduce variability in the structured output.

Motivating example: Stock Honda Passport, beginner, "wants something challenging." In V2, the model still generated a Moderate trail plan with `rig_notes` that said the trail would be "a fun challenge for a capable SUV" with no redirect or capability reframe. This was the last remaining difficulty ceiling violation I had to solve.

Delta: Mean eval score: 0.87 --> up from 0.78. TC10 now passes: `difficulty_rating` is "Easy," `rig_notes` explicitly mentions that "challenging" for a stock Passport means dirt roads rather than rock crawling, and the safety warnings include tips about not overextending the vehicle. The one remaining partial failure is TC06 (Baja, 7 days, group of 6)since `group_size` returned as 3 (number of vehicles) instead of 6 (number of people) a persistent ambiguity in the prompt field definition.

Conclusion: The redirect instruction fixed the vague destination calibration gap nicely. The temperature reduction helped, we had fewer cases malformed JSON or mid-response format breaks. The TC06 `group_size` ambiguity (people vs. vehicles) would be fixed in V4 by clarifying the field definition in the system prompt and explicitly asking the user for individual headcount, not vehicle count, in the conversation.

---

### V4 — Fixed group_size ambiguity in prompt and conversation

Change: Clarified the `group_size` field definition in the system prompt to mean total number of people not the number of vehicles. Also added a conversation guideline instructing the bot to ask "how many people total will be on this trip?" instead of the ambiguous "group size" phrasing.

Motivating example (TC06): Baja trip, 6 people across 3 vehicles. V3 returned `group_size: 3` (vehicle count) instead of `group_size: 6` (people count). The system prompt said only "group size" which left the model guessing between the two interpretations.

Delta: Mean eval score: 0.89 --> up from 0.87. TC06 now passes with `group_size: 6`. There was also no regressions on other test cases.

Conclusion: The fix was straightforward explicit field definitions in the prompt remove ambiguity the model would otherwise resolve by guessing. 

---

## Part 3: Code Walkthrough (~260 words)

A user types a message and presses Send. `static/js/main.js:sendMessage()` where it collects the textarea value, disables the send button, appends a user bubble to the DOM via `appendUser()`, and shows the typing indicator via `showTyping()`. It then the post `{ message: text }` to `/api/chat` via `fetch`.

The Flask route `app.py:chat()` retrieves the conversation history from `session`, appends the new user message, and calls `get_chat_response()`. That function prepends the 150 line system prompt to the full conversation history and sends it to `gpt-4o` via the OpenAI SDK with `temperature=0.7`. The full conversation history in every request is how multi-turn context is maintained. The model has no memory of its own so the client sends the entire conversation each time.

The response text is passed to `extract_json_plan()`, which uses a regex to find a `\`\`\`json ... \`\`\`` fenced block. If the block is found, it parses the JSON and returns it separately from the display text. The route returns `{ reply, plan, turn }`. Back in the frontend, `main.js` calls `appendBot(data.reply)` to render the conversational text, then calls `showPlan(data.plan)` if a plan is present, which populates and reveals the modal overlay.

Design decision: I stored the conversation history in Flask's server side session rather than sending the full history from the frontend. The alternative was storing history in `localStorage` and sending it with each request but this would expose the full conversation to client-side inspection and manipulation, including potential prompt injection via history entries. Server side session storage was the better approach because it makes the history tamper-resistant without adding a database.

---

## Part 4: AI Disclosure & Safety (~200 words)

I used Claude (claude.ai) as my primary coding assistant throughout this project.

Three specific failures and recoveries:

1. Claude initially failed with handling, it generated session code that stored history as a plain list without accounting cookie limits. There was times where long conversation truncated history. I mainly saw this during the manual testing so I changed it to storing only role/content and not full API response objects. 

2. Claude's first regex for pulling the JSON block out of the model's response used a greedy match that broke when the model returned two code blocks in one response. I switched it to a non-greedy match and wrapped the parse in a try/except so a bad parse returns None instead of crashing the whole response.

3. Claude wrote the eval scorer using positional indexing on the API response instead of filtering by content type. When the API returned a tool-use block first it crashed. I rewrote it to pull the output directly from response.choices[0].message.content as a plain string and handle the JSON extraction from there.

Safety risk and mitigation: The biggest safety risk is hallucinated trail recommendations. The model can confidently name trails that don't exist or assign difficulty ratings that don't match real conditions. My mitigation was constraining the system prompt to named OHV areas instead of specific trails and tying difficulty ratings to vehicle specs through a calibration table rather than leaving it up to the model's judgment. The accepted limit is that TrailMate is a planning tool not so much a safety authority. Users might want to verify any route against real sources like AllTrails or near by ranger station before heading out.