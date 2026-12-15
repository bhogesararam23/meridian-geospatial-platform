# Static-analysis baselines (issue #22)

Ratchet files so existing debt does not block PRs, but **new** findings fail CI.

| File | Tool | CI behaviour |
|---|---|---|
| `mypy-baseline.txt` | `mypy` + `mypy-baseline filter` | New mypy errors fail `python-static-quality` |
| `bandit-baseline.json` | `bandit -ll -b …` | New medium+ findings fail; High severity must be empty |

Regenerate only when intentionally accepting resolved debt removal or a reviewed new baseline:

```bash
mypy meridian --ignore-missing-imports --no-error-summary --no-pretty --hide-error-context \
  | sed 's#\\#/#g' | grep -E ': error:' \
  | mypy-baseline sync --baseline-path baselines/mypy-baseline.txt --sort-baseline --no-colors

bandit -r meridian scripts -ll -f json -o baselines/bandit-baseline.json
```

Do not grow baselines to silence new defects without filing a follow-up.
