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


STYLE_PROMPTS = {
    "balanced": "Balanced. Mix value and bluffs with attention to pot odds.",
    "nit": "Nit. Very tight, reserve big pots for premium hands.",
    "tag": "Tight aggressive. Select strong ranges and take initiative.",
    "lag": "Loose aggressive. Play wider and apply pressure in position.",
    "tight_passive": "Tight passive. Protect your stack. Avoid marginal calls and raises.",
    "loose_passive": "Loose passive. See more flops cheaply and rarely bluff.",
    "station": "Calling station. Play wide and prefer calls to raises with showdown value.",
    "maniac": "Maniac. Very wide range, frequent pressure and large bluffs.",
}


async def request(profile, view):
    style = STYLE_PROMPTS[view.get("style", "balanced")]
    data = dict(
        model=profile["model"],
        messages=[
            {"role": "system", "content": PROMPT + "\nYour playing style: " + style},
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
        return parse_action(response.json()["choices"][0]["message"]["content"])


def _unique_fields(pairs):
    # json.loads normally lets the last duplicate key silently win.
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("repeated action field")
    return fields


def parse_action(content):
    if not isinstance(content, str):
        raise ValueError("expected a JSON action")
    answer = json.loads(content, object_pairs_hook=_unique_fields)
    if not isinstance(answer, dict) or "action" not in answer:
        raise ValueError("expected an action object")
    action = answer["action"]
    if action == "raise":
        if set(answer) != {"action", "to"} or type(answer["to"]) is not int:
            raise ValueError("invalid raise")
        return action, answer["to"]
    if set(answer) != {"action"} or action not in ("check", "fold", "allin", "call"):
        raise ValueError("invalid action")
    return action, 0
