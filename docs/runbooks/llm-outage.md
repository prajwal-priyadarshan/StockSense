# Runbook: LLM provider outage or budget exhausted

**Symptom:** chat answers are plain templated sentences, deep analyses report a labelled fallback, or
logs show `BudgetExceeded` or provider errors.

What the system does by itself:
- The Narrator falls back to a deterministic template (each computed fact as a sentence, with its
  citation) when no model is configured, the provider fails, or the model's output fails numeric validation.
  The result records `source = template` and the reason.
- The Event Analyst has the same fallback shape: a failed extraction produces no evidence rather than a
  guessed one.
- The gateway enforces a daily budget before every call and refuses once it is spent.
- Numbers always come from code, so an outage degrades wording, not correctness.

Steps:
1. Decide which it is: provider outage (errors, timeouts) or budget (`BudgetExceeded`).
2. Provider outage: check the provider's status page. If it is a rate limit on a free tier, wait for the reset.
   To switch provider, change `LLM_BASE_URL`, `LLM_API_KEY` and `LLM_MODEL` (any OpenAI-compatible endpoint)
   and restart the gateway. Check the provider's data terms first (verification item V20).
3. Budget: the spend counter is per calendar day and held in memory, so it resets at the date change and
   also when the process restarts. Do not restart the gateway to get around a cap. Raise the limit only
   deliberately, and record why.
4. Do not edit the code to skip the numeric validation to make output appear. A template answer is correct
   behaviour.
5. If a replay or deep-analysis run was in progress, it finishes with a labelled partial result; rerun it
   after recovery.

**Note:** no live model has been called yet (REMAINING-WORK X-03); this runbook describes the designed and
unit-tested behaviour.

**Status:** written 2026-11-16, not yet walked through.
