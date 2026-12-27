"""One stateless, seat-scoped OpenAI-compatible chat completion per decision."""

import json

import httpx

PROMPT = """You play a no-limit Hold'em freezeout. The preflop big blind or first postflop wager (even a short shove) counts
as bet one. Only full raises add to the five-bet cap per street, including heads-up.
You see only your own hole cards and public state. Never infer hidden information from player names.
Your zero-based seat is actor. Cards use T for ten and shdc for suits. Events are
[street,seat,action,total_on_street]. Stack is initial chips, chips are remaining.
Use pot odds, position, ranges, tournament survival and value. Respond ONLY with a single JSON object.
Allowed examples: {"action":"fold"}, {"action":"check"}, {"action":"call"},
{"action":"raise","to":1200}, {"action":"allin"}. Use only legal actions:
fold/check/allin require the corresponding true field. call requires positive call (additional chips).
raise requires non-null minimum. For a bet or raise, to is the TOTAL for the street, an integer
between minimum and maximum inclusive. No commentary, markdown or extra keys."""


async def request(profile, view):
    data = dict(
        model=profile["model"],
        messages=[
            {"role": "system", "content": PROMPT},
            {
                "role": "user",
                "content": json.dumps(view, ensure_ascii=False, separators=(",", ":")),
            },
        ],
    )
    headers = {"Authorization": "Bearer " + profile["key"]} if profile["key"] else {}
    async with httpx.AsyncClient(timeout=12, trust_env=False) as client:
        response = await client.post(
            profile["url"].rstrip("/") + "/chat/completions", json=data, headers=headers
        )
        response.raise_for_status()
        answer = json.loads(response.json()["choices"][0]["message"]["content"])
    action = answer["action"]
    if action == "raise":
        if set(answer) != {"action", "to"} or type(answer["to"]) is not int:
            raise ValueError("invalid raise")
        return action, answer["to"]
    if set(answer) != {"action"} or action not in ("check", "fold", "allin", "call"):
        raise ValueError("invalid action")
    return action, 0
