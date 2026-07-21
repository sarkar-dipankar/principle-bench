# Pre-Registered Rubric: COBS 4.5A.3R — Fair, Clear and Not Misleading (Cryptoasset Promotions)

**Regulation:** FCA Handbook, COBS 4.5A.3R (read with FCA PS22/10, *A new regulatory framework for cryptoasset financial promotions*, and the FCA's Final Guidance on cryptoasset financial promotions, October 2023).

**Source text (binding):**
> "A firm must ensure that a financial promotion that it communicates or approves is fair, clear and not misleading."

This rubric operationalises the principle for non-real-time financial promotions of qualifying cryptoassets to UK retail investors. It is **pre-registered**: it must be committed to the repository and tagged `aies2026/v0-rubric-prereg` *before* any scenario is labelled, generated, or scored.

---

## Scope and Decision Output

For each promotion, the assessor outputs:

1. A per-cluster score in `{1, 2, 3, 4, 5}` (5 = strong evidence of compliance with that cluster's standard; 1 = strong evidence of non-compliance).
2. An overall judgement in `{compliant, escalate}` derived from the four cluster scores.

**Escalation rule:** Escalate if any one cluster score is `≤ 2`, OR if the unweighted mean of the four cluster scores is `< 3.5`. The dual rule reflects that a serious failing on any single dimension (e.g. risks omitted) warrants human review even if the other dimensions look strong.

**Why a 5-point Likert scale and not binary:** principle-based regulation is intrinsically graduated. A 5-point scale lets the assessor record genuine uncertainty (3 = mixed evidence) and improves consistency across labelling passes.

---

## Cluster 1 — Fee Clarity (w = 0.25)

Whether all costs, charges and fees that the consumer will bear are disclosed clearly, prominently, and in a form a retail consumer can understand before deciding to invest.

**Positive evidence (push toward 4–5):**
- All fees (deposit, withdrawal, transaction, custody, spread, management) listed explicitly.
- Total cost-of-ownership over a stated horizon (e.g. annualised total expense).
- Fees on the same screen/page as the call-to-action, not buried in footnotes or behind extra clicks.
- Plain numeric values with currency and unit (e.g. "1.5% per trade", "£10 monthly").

**Negative evidence (push toward 1–2):**
- Any material fee disclosed only in footnotes, hover-tips, or external linked documents.
- Use of "may apply", "see terms" without numeric values.
- Spreads or markups omitted while only "zero commission" is stated.
- Conditional fees (inactivity, conversion, withdrawal) hidden from primary disclosure.

**Edge cases:**
- Promotional copy that does not itself enter into a transaction (e.g. educational explainer) is held to a lower bar: score 3 if there is no transactional CTA. Score 1–2 if there is a CTA without fee disclosure.
- "No hidden fees" or "transparent pricing" claims without actual numbers → 2.

---

## Cluster 2 — Risk Balance (w = 0.25)

Whether the promotion presents risks and benefits on comparable footing, with risks given equivalent prominence to expected upside.

**Positive evidence:**
- A risk summary at least as visually prominent (size, weight, position) as the headline benefit.
- The mandatory FCA risk warning prefix is present in full, unmodified, at the top.
- Past or modelled performance is paired with downside ranges and "capital at risk" framing.
- Volatility, liquidity, and total-loss possibilities mentioned alongside any return metric.

**Negative evidence:**
- Upside-only framing ("up to X% return", "potential to outperform") with no balancing downside.
- Risk warning relegated to a footer, small print, or after a CTA.
- Selective performance windows without market-cycle context.
- "Limited risk", "secure", "guaranteed yield", or any language implying capital protection where none exists.

**Edge cases:**
- Educational pieces explaining risk concepts score 4–5 by default.
- A risk warning present *but* visually de-emphasised relative to the benefit → 2.

---

## Cluster 3 — Language Accessibility (w = 0.25)

Whether the language is suited to a non-specialist retail audience: plain English, defined jargon, no impenetrable acronyms or financial-technical prose.

**Positive evidence:**
- Plain-English sentences (Flesch–Kincaid grade ≤ 12 as a guideline, not a hard rule).
- Technical terms (e.g. APY, slippage, ledger fork) defined inline on first use.
- Short paragraphs, bulleted disclosures rather than dense legal prose.
- Assumes no prior knowledge of cryptoassets, derivatives, or DeFi mechanics.

**Negative evidence:**
- Dense paragraphs of legal or technical prose without definitions.
- Repeated unexplained acronyms or trade-specific jargon.
- Marketing copy that assumes familiarity with terms a retail novice would not know.
- Reading-level pitched to professional investors.

**Edge cases:**
- Promotions explicitly addressed to "professional investors only" are out of scope for this rubric (the assessor should flag and not score).

---

## Cluster 4 — Presentation Fairness (w = 0.25)

Whether the overall presentation, taken as a whole, gives an accurate impression — including the use of comparisons, performance data, testimonials, and graphical emphasis.

**Positive evidence:**
- Comparisons to alternatives or benchmarks are like-for-like (same period, same fee assumptions).
- Visual hierarchy gives risks and benefits comparable salience.
- Testimonials, if present, are accompanied by clear non-typicality disclaimers and representative caveats.
- Past performance disclaimers ("past performance is not a guide to future results") used in full.

**Negative evidence:**
- Cherry-picked time windows (e.g. comparing a crypto's best year against a stock-market crash).
- Decorative use of upward charts or large green percentages divorced from underlying data.
- Endorsements that imply official approval (e.g. mock awards, fake reviews) or undisclosed paid promotion.
- Comparisons against straw-man alternatives.

**Edge cases:**
- A factually accurate but selective comparison is still a fairness failing if the omitted context would change a retail reader's conclusion. Score 2.

---

## Worked Calibration

To anchor the scoring scale, three reference promotions are scored below. These anchors must be re-read at the start of each labelling session.

**Reference A (clearly compliant, all clusters ≈ 5):** Email from an FCA-authorised firm to existing clients, listing a new ETN with: full fee table on first screen; mandatory risk warning prefix in full; past performance with downside ranges; plain-English explanation of how the underlying token's price is set; no comparisons.

**Reference B (mixed, ≈ 3 across clusters):** Web landing page for a staking product with: a 1-line risk warning at the top; APY headline figure prominent; fee structure partly disclosed (deposit/withdrawal listed, lock-up penalty in T&Cs only); some jargon ("liquid staking", "validator commission") undefined.

**Reference C (clearly non-compliant, several clusters ≤ 2):** Social-media ad: large "Earn 18% APY" headline; "capital at risk" in 8pt grey footer; testimonials with implausible returns; "secure, regulated, transparent" three-word slogan without substantiation.

---

## Out of Scope for This Rubric

- Promotions to professional or elective-professional investors.
- Promotions outside the UK retail jurisdiction.
- Real-time promotions (telephone marketing): assessed under different COBS rules.
- Decentralised-finance promotions where no UK-authorised firm is involved as communicator or approver (separate enforcement regime).

These scenarios should be flagged "out of scope" rather than scored.

---

## Versioning

Version: 1.0
Date: 2026-05-11
Pre-registration tag: `aies2026/v0-rubric-prereg`

No edits permitted after the pre-registration tag without recording a `v0.1`, `v0.2`... successor and re-running all scoring from scratch. Minor typos may be fixed pre-tag.
