# Rules for coding agents in this repository

The owner's project rules are in `docs/plan/AGENTS.md` (Arabic). They are binding. Read that file first, then the plan file for the system you are touching (`docs/plan/README-AR.md` lists them; `docs/plan/00-Progress.md` is the decision log, D01 to D252).

Rules that most often decide a change:

1. For every task: research first (prefer something already built and proven), test it, verify, then document the result and what was not tested in `docs/plan/31-Validation.md`.
2. Present the best three options to the owner and build only after he picks.
3. Sixteen modules, one PostgreSQL schema each (D200, D250). A module never imports another module's `models` or `ledger`; `backend/tests/unit/boundaries` enforces it. Change a record and record its event in one transaction. Every modifying request carries a stable operation id.
4. Every screen follows `docs/DESIGN.md` («سماء», D252). No colour or component outside it. Arabic, right to left, Western digits, no product name or logo until the name is decided.
5. Use the documents' exact Arabic wording for buttons and labels. Where the documents are silent, list the wording you wrote so the owner can review it.
6. No secrets in the repository. Keys live in `.env`, which is ignored.
7. The build order and what blocks each step are in `docs/plan/33-Build-Plan.md`.
