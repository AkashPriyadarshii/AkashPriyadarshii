# Maintenance

Owner: Akash Priyadarshi
Merge budget: 1 open routine PR
Report: GitHub Actions logs + failure email to the owner
Baseline: `python3 -m unittest discover -s scripts -p 'test_*.py'` green on 2027-01-02

## Active routines

| Routine | Cadence | Command | Pass condition | Owner |
|---|---|---|---|---|
| contrib-graph | daily 00:00 UTC (`contrib.yml`) | `python3 scripts/gen_contrib.py` | tests green; both SVGs validate; current-year assets; previous year archived to `assets/archive/contrib-YYYY-*.svg`; commit only when changed | Akash Priyadarshi |
| readme-facts | weekly Mon 04:20 UTC (`readme-facts.yml`) | `python3 scripts/gen_readme_facts.py` | tests green; only `<!-- AUTO:… -->` blocks change; non-zero exit on API/RSS failure; commit only when changed | Akash Priyadarshi |
| profile-monitor | weekly Mon 05:30 UTC (`monitor.yml`), read-only | `python3 -m unittest discover -s scripts -p 'test_*.py' -v; python3 scripts/gen_contrib.py --check; python3 scripts/gen_readme_facts.py --check; python3 scripts/check_links.py` | all four exit 0; a red run is the self-heal trigger (failure email) | Akash Priyadarshi |
| deps-actions | weekly, grouped PR (`.github/dependabot.yml`) | review the PR diff and `Merge` | at most 1 grouped PR per week; only SHA + version-comment changes; never auto-merged | Akash Priyadarshi |
| routine-review | quarterly | read this file's Log and first-run table | every routine kept, changed or retired with a reason | Akash Priyadarshi |

## Queued

| Routine | Score | Why queued |
|---|---|---|
| duplicate-unifier | 6 | one README plus four small scripts; nothing to deduplicate yet |
| link-check daily | 6 | weekly is enough for a README that changes rarely |

## Retired

| Routine | Retired on | Reason |
|---|---|---|

## First run - 2027-01-02

| Routine | Exit | Evidence (verbatim, trimmed) | Time | Verdict |
|---|---|---|---|---|
| unit tests | 0 | `Ran 24 tests in 0.049s` / `OK` | 0.4s | PASS |
| contrib-graph (archive 2026) | 0 | `wrote assets/archive/contrib-2026-light.svg`, `wrote assets/archive/contrib-2026-dark.svg` (365 cells, 4,982 contributions, 2026-01-01..2026-12-31) | 2s | PASS |
| contrib-graph (current year) | 0 | `committed SVGs ok` (2 cells, 2027-01-01..2027-01-02, 82 contributions) | 0.2s | PASS |
| readme-facts | 0 | `README facts updated` then `README facts are up to date` (6 merged external PRs, 5 RSS posts, kharcha v1.0.11) | 1.0s | PASS |
| profile-monitor (links) | 0 | `all 32 links ok` (2 known bot-blocks allowed: buymeacoffee 403, linkedin 999) | 2.3s | PASS |
| actionlint (dev check) | 0 | `ACTIONLINT_EXIT=0` on `contrib.yml`, `readme-facts.yml`, `monitor.yml` | 1s | PASS |
| deps-actions | n/a | grouped config live on `main`; no Dependabot PR opened yet | n/a | BLOCKED until first PR |

## Log

| Date | Routine | Result | Evidence | Follow-up |
|---|---|---|---|---|
| 2027-01-02 | contrib-graph | PASS | archived 2026 (365 cells, 4,982) and rendered 2027 (2 cells, 82) | none |
| 2027-01-02 | readme-facts | PASS | 24 merged external PRs available, top 6 written; 25 RSS posts available, latest 5 written | none |
| 2027-01-02 | profile-monitor | PASS | 24 tests OK; SVGs valid; links 32/32 ok | none |
| 2027-01-02 | deps-actions | BLOCKED | first grouped PR not opened yet | merge `setup-python v7.0.0 → v7.1.0` PR when it opens |

## Report template

```markdown
# Maintenance report - <date>

Routines due: <n> - passed: <n> - failed: <n> - blocked: <n>

## Failures

| Routine | What failed | Evidence | Follow-up |
|---|---|---|---|

## PRs opened

| PR | Routine | Merge budget used |
|---|---|---|

## Next actions

1. <one action>
```

## Policy note

GitHub's Acceptable Use Policies prohibit inauthentic activity, spam, automated bulk activity and
rank-abuse (automated starring/following); they do not restrict scheduled workflows from writing
to the owner's own repository. Scheduled writes here are limited to this repo's generated data
(contribution SVGs and marked README fact blocks). Dependency bumps stay behind a manual Merge.
