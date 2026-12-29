# ADR-004: Pages, and who may approve them

- Status: accepted (T-010, 2026-12-29)
- Decider: Rinil

## Context
People write documents in Navigator from what is in Harbour. I need to be able to show who wrote one, who
approved it, and exactly which text they approved, without opening a way around document access.

## Decision
1. A page is as closed as its sources. Only someone who can read every source document can open it, and
   Harbour answers that question on every open (`POST /documents/readable`). If it does not answer, the page
   stays closed. A page with no sources is open to the teams its author picks, out of the author's own.
2. Any colleague with that access can approve, except the author. I first planned on Compliance only, but
   Compliance can read 14 of my 54 documents, so it could not check most pages against their sources.
3. An approval belongs to one exact version. The text is locked while it is in review, and a change to an
   approved page is a new version. The approved one stays in place until the new one is approved.
4. Every step goes on Navigator's own sealed log with a hash of the text. The tamper check compares each
   approved page with the hash that was signed off, and a page that does not match is not shown to anyone.
5. A page is saved as the editor's document tree, and only a short list of blocks and formatting is let in.
   HTML is never stored, so a page cannot carry a script or a tracking image to its reader.

## Consequences
Good: access rules have no exception for reviewers, and an approval can be proved later.
Trade-offs: a page built from documents of several teams needs a reviewer who holds all of those roles. Text
pasted from a document that is not listed as a source is not noticed, so the reviewer has to catch it. A draft
can hold private data until it is sent for review, when it is refused.
