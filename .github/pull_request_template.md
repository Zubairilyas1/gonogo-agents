Closes #

## What
<!-- What changed and why. Mention the task id (Zxx / Sxx). If stacked: "Stacked on #N". -->

## How to test
```bash

```

## Definition of Done
- [ ] Uses `libs/contracts` models; inputs/outputs validated
- [ ] ruff + mypy clean
- [ ] Tests added and passing (happy path + failure case)
- [ ] `/health` + `/ready`, config from env, no localhost, no secrets
- [ ] Dockerfile / K8s manifest updated (if a service)
- [ ] Trace records + evidence ids (if agent/scorer code)
- [ ] README updated
- [ ] AI-usage log updated
