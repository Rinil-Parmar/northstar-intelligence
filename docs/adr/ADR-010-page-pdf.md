# ADR-010: An approved page as a PDF

- Status: accepted (T-046, 2026-12-31)
- Decider: Rinil

## Context
An approved credit memo has to leave the app: it goes in the credit file, to a committee, or to an auditor. A copy
on somebody's laptop cannot be corrected later, so it must say by itself what it is, who approved it and when.

## Decision
1. Only an approved version can be downloaded, and the server decides that, not the button. The rules for opening the
   page apply: the reader must be able to read every source, and the text must still match the approval on the
   sealed log.
2. The file shows the version, who wrote and approved it, when, who downloaded it, the fingerprint of the approved
   text, and a numbered list of sources. A memo also says that approving it does not approve the loan.
3. If a newer version is approved, or the credit figures changed since, the file says so at the top.
4. Each download goes on the page's sealed log with the SHA-256 of the exact file.
5. We make it with [Typst](https://pypi.org/project/typst/), not WeasyPrint as first planned. WeasyPrint needs
   [extra system libraries on Windows](https://doc.courtbouillon.org/weasyprint/stable/first_steps.html), and Typst
   is one Python package that brings its own fonts, so the file looks the same on every machine.
6. The page goes in as data, never as part of the layout's code. Text that somebody types cannot run.
7. Typst checks each file against its rules for PDF/UA-1, the standard for screen readers, and refuses to write one
   that breaks them.

## Consequences
Good: the paper copy carries its own proof of what was approved, and we know who took one.
Trade-offs:
- The fingerprint is not a digital signature. An outsider needs us to check it against our log. A signature needs a
  certificate and a place to keep its key, so it belongs with deployment (T-019).
- The built-in fonts have no Chinese letters and no emoji. A page with one is refused, and the message names the
  letter, because a file with holes in it is worse than none.
- We know who downloaded a file, not where it went after that.
- Automatic checks cannot tell whether a file reads well aloud. Nobody has tried one with a screen reader yet.
