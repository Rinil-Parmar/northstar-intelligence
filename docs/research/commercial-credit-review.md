# How Canadian banks use AI in commercial credit

What I found before building T-044, as of 2026-12-29. These are the banks' own claims unless noted. Links
marked "summary only" are ones I saw in search results and did not read in full.

| Bank | What it does | Who decides |
|---|---|---|
| Scotiabank | Two agents in Commercial Navigator: one spreads financial statements (about an hour down to under a minute), one handles credit administration (up to 30% faster). How accurate they are is not described. [1] [2] | Bankers |
| TD | TD Credit Assist (US) writes a first draft of six memo sections with citations, from as much as three days down to under 30 minutes. [3] | Bankers |
| BMO | Aura drafts commercial credit write-ups. [4, summary only] | Underwriters |
| CIBC | CAI 2.0 workspace can compare credit agreements side by side. [5, summary only] | Employees |
| RBC | 45% of small business credit decided automatically in 2025, with a 90% target for 2027, as reported in [2]. I did not confirm it with RBC. | The system, for small loans |
| National Bank | I found nothing public. | - |

The regulator's side: OSFI Guideline E-23 on model risk takes effect in May 2027 and covers AI. [6]

## What I took from it
- The useful order is figures first, memo second. Scotiabank automates the spreading, TD and BMO the writing. A
  memo on unchecked figures only hides the mistakes better, so step 1 is the figures.
- In every commercial product above a person decides, so ours has no approve or decline button.
- None of the sources says how a wrong number is caught. That is where we put the work: every number is checked
  against its passage, the statements against themselves, and accuracy is measured in `evals/credit.py`.

## Sources
1. https://www.beri.net/article/scotiabank-commercial-navigator-ai-agents-financial-statement-analysis-credit-administration-scotia-intelligence-commercial-banking
2. https://ncfacanada.org/scotiabank-ai-agents-commercial-lending/
3. https://ffnews.com/news/td-launches-credit-assist-turning-days-of-commercial-credit-work-into-minutesc-223d31f6
4. https://ai.bmo.com/?p=572
5. https://cibc.mediaroom.com/2026-07-31-CIBC-introduces-the-first-enterprise-wide-agentic-AI-workspace-in-Canadian-banking
6. https://www.osfi-bsif.gc.ca/index%2Ephp/en/news/backgrounder-guideline-e-23-model-risk-management
