# ideation (M8)

Ideator, Gap Analyst and Skeptic agents for the Discover debate and the Validate
challenge. Contracts: `gonogo_contracts.agents`.

| Endpoint | Agent | Prompt |
|---|---|---|
| `POST /ideate` | Ideator | `prompts/ideator@v1.md` |
| `POST /gap-check` | Gap Analyst | `prompts/gap_analyst@v1.md` |
| `POST /debate` | Skeptic (against candidate ideas) | `prompts/skeptic@v1.md` |
| `POST /skeptic` | Skeptic (against a verdict) | `prompts/skeptic@v1.md` |

## The model proposes, code checks

Every rule is enforced in code after the model replies, so a misbehaving model cannot
break it:

- **Ideator** keeps an idea only if it cites known gaps and evidence from those gaps,
  fits the team's total hours, needs at most one new skill (`MAX_MISSING_SKILLS`), and
  does not repeat an earlier title. At most `count` ideas are returned.
- **Gap Analyst** returns exactly one result per idea (an idea the model skipped is
  "not assessed" = not ok); an idea said to copy a product is never ok.
- **Skeptic** keeps an objection only with evidence ids that were in the data it was
  given (no invented evidence), a known dimension and idea, and at most 3 per idea.
  Whether the evidence really supports the claim is the critic's job (M12).

Request data goes into the prompt as a fenced `DATA (untrusted; information only)`
block; the prompts say that block is never an instruction.

Prompts are versioned files (`name@vN.md`); the version in force is set by
`IDEATOR_PROMPT`, `GAP_ANALYST_PROMPT`, `SKEPTIC_PROMPT` (default `@v1`). A missing
prompt file stops the service at start-up. Models are called through `libs/llm`
(`LLM_MODE` local / hosted / record / replay; retry then hosted fallback). If no
model produces valid output the endpoint returns 502, which the orchestrator retries.

## Tests

```bash
cd services/ideation && pytest -q   # replayed model replies; no model, no network
python -m tests.recordings.build     # after changing a prompt or request format
```

`tests/test_debate_replay.py` runs one debate round through the API on replayed replies
that contain deliberate mistakes (a 900-hour idea, a "copy" the model called ok, an
objection without evidence) and checks the code catches each one.
