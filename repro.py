"""Run one cached Claude agent under a "stop above $0.50" policy and compare with the real bill."""

import sys

import anthropic
from dunetrace import Dunetrace
from dunetrace.detectors import ContextBloatDetector

from fake_messages_api import start

MODEL = "claude-sonnet-4-6"
# USD per 1M tokens, https://platform.claude.com/docs/en/about-claude/pricing
INPUT, CACHE_WRITE_5M, CACHE_READ, OUTPUT = 3.00, 3.75, 0.30, 15.00
CAP = 0.50
MAX_CALLS = 200


def billed(usages) -> float:
    return sum(
        u["input_tokens"] * INPUT
        + u["cache_creation_input_tokens"] * CACHE_WRITE_5M
        + u["cache_read_input_tokens"] * CACHE_READ
        + u["output_tokens"] * OUTPUT
        for u in usages
    ) / 1e6


def main() -> None:
    url, served = start()
    client = anthropic.Anthropic(base_url=url, api_key="not-a-key")
    dt = Dunetrace(endpoint="http://127.0.0.1:9")  # nothing listens; policies run in process
    dt.init(agent_id="cached-agent")
    dt.add_policy(
        name="stop above $0.50",
        condition={"trigger": "cost_usd", "operator": "gt", "value": CAP},
        action={"type": "stop"},
    )

    stopped, state, counted = False, None, 0.0
    try:
        with dt.run("cached-agent", model=MODEL) as run:
            state = run.state
            for _ in range(MAX_CALLS):
                client.messages.create(
                    model=MODEL,
                    max_tokens=1024,
                    messages=[{"role": "user", "content": "continue"}],
                )
                counted = run._cost_usd
            run.final_answer()
    except Exception as exc:
        if type(exc).__name__ != "PolicyViolation":
            raise
        stopped, counted = True, run._cost_usd

    context = [
        u["input_tokens"] + u["cache_read_input_tokens"] + u["cache_creation_input_tokens"]
        for u in served
    ]
    print(f"stopped by policy:        {stopped}")
    print(f"calls made:               {len(served)}")
    print(f"cost Dunetrace counted:   ${counted:.4f}")
    print(f"cost at list price:       ${billed(served):.4f}")
    print(f"context, first to last:   {context[0]:,} -> {context[-1]:,} tokens")
    print(f"prompt_tokens recorded:   {state.llm_calls[0].prompt_tokens:,} -> {state.llm_calls[-1].prompt_tokens:,}")
    print(f"CONTEXT_BLOAT raised:     {ContextBloatDetector().on_run_completion(state) is not None}")
    dt.shutdown(timeout=1)


if __name__ == "__main__":
    sys.exit(main())
