# Integration Workflow (single `main`, no feature branches)

1. **Same base.** Everyone starts from the same accepted commit on `main`
   (announced by Abi, e.g. the F03 commit).
2. **Owned paths only** (see `docs/CODE_OWNERSHIP.md`). Shared files → ask Abi.
3. **Test locally:** your module tests + `pytest backend/tests/integration`
   (+ `flutter test` for frontend work).
4. **Deliver a patch**, not a push: `git format-patch <base>..HEAD -o patches/`
   and send it to Abi after a self-review. `patches/` is not committed.
5. **Abi integrates:** `git am` each patch on `main`, runs the full suite, then
   is the **only** person who pushes to remote `main`.
6. **Preserve local work** before syncing: commit it locally (or `git stash`),
   then `git pull --rebase` from the accepted `main`. Never discard others' work.
7. **No force push, no `reset --hard`, no history rewrite** on shared history.
8. **Stop on conflict or red tests.** If a patch does not apply cleanly or any
   test fails, do not publish; the patch author fixes and resends.
9. Contract changes (`contracts/`, `core/contracts/`) need Abi's approval and
   updated contract tests in the same patch.

## 8. Daily team integration flow
```mermaid
flowchart TD
  S([Accepted main commit]) --> A1[Abi: edit owned paths]
  S --> J1[Janet: edit owned paths]
  S --> R1[Rishi: edit owned paths]
  A1 --> A2[module + integration tests]
  J1 --> J2[module + integration tests]
  R1 --> R2[module + integration tests]
  J2 --> JP["git format-patch, send to Abi"]
  R2 --> RP["git format-patch, send to Abi"]
  A2 --> I[Abi: git am patches on main]
  JP --> I
  RP --> I
  I --> T{full test suite green<br/>and patches apply cleanly?}
  T -- no --> F[stop: author fixes and resends] --> I
  T -- yes --> P[Abi pushes main] --> S2([New accepted commit])
  S2 --> N["Everyone: commit or stash local work, then git pull --rebase"]
```

## Line endings
`.gitattributes` normalizes text to LF in the repo (`*.bat`/`*.cmd`/`*.ps1` CRLF)
and marks audio, images and model files as binary.
