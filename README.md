# cached-token-cost-cap

Dunetrace can stop an agent run when its cost passes a limit. With Claude and prompt caching, the limit is reached far too late.

Dunetrace's Python SDK reads the prompt size from `usage.input_tokens`. In [Anthropic's API](https://platform.claude.com/docs/en/build-with-claude/prompt-caching) that field covers only the tokens after the last cache breakpoint. Tokens read from or written to the cache are in two other fields, which the SDK ignores. For a cached agent that is nearly the whole prompt.

## Result

One agent with a 20,000-token cached prefix, growing by 1,500 tokens a call, on `claude-sonnet-4-6`, under a "stop above $0.50" policy:

| | dunetrace 0.6.1 | Patched |
|---|---:|---:|
| Calls before the policy stopped it | 84 | 20 |
| Cost Dunetrace counted | $0.5060 | $0.5075 |
| Cost at Anthropic's list price | $3.1202 | $0.5075 |
| Prompt size recorded on the last call | 8 tokens | 50,008 tokens |
| Real prompt size on that call | 146,008 tokens | 50,008 tokens |

The context-growth detector has the same blind spot. In the first run the context grew 6.8 times and `CONTEXT_BLOAT` was not raised, because every call was recorded as 8 tokens.

## Run

```sh
pip install -r requirements.txt
python repro.py     # warns that no Dunetrace backend is running, which is expected
```

With the patch:

```sh
git clone https://github.com/dunetrace/dunetrace
git -C dunetrace checkout 80f8670
git -C dunetrace apply "$PWD/patches/python-sdk.patch"
PYTHONPATH=dunetrace/packages/sdk-py python repro.py
```

## The patch

`patches/python-sdk.patch` counts cache reads and writes as part of the prompt, for normal and streamed responses. It prices them at Anthropic's rates (0.1x and 1.25x of input) and sends them with the event. It adds 7 tests, of which 6 fail without the fix. The rest of the SDK's unit tests give the same result with and without it on Windows: 10 fail either way. `tests/test_integrations` was not run.

## Limits

- No real API calls. `fake_messages_api.py` answers the real `anthropic` client with usage numbers shaped as Anthropic documents them.
- The patch prices every cache read at 0.1x. That is right for Sonnet 4.6, but [Anthropic charges](https://platform.claude.com/docs/en/about-claude/pricing) 0.05x on Opus and Sonnet 5.5/5.6 and 0.025x on Fable and Mythos 5.1/5.2, so it overcounts those. One-hour cache writes (2x) are undercounted.
- The API and the alerts worker call `estimate_cost()` without the new cache counts. With only this patch, the costs they show would go from too low to too high, so they need the same change.
- The TypeScript SDK reads the same single field (`auto.ts`, `run.ts`). That is from reading the code, and it is not patched here.

`LICENSE` covers my files only; the upstream licence is in `patches/LICENSE`. `patches/` contains lines from Dunetrace, licensed under Apache 2.0.

Independent work, not affiliated with Dunetrace or Anthropic. Written with AI assistance.
