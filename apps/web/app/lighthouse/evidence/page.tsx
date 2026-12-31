import Link from "next/link";

import { Evidence, EvidenceRefused } from "@/components/Evidence";
import { getRoles } from "@/lib/auth";

// Lighthouse refuses anyone outside Compliance too. This only saves them from a page full of errors.
export default async function EvidencePage() {
  const allowed = (await getRoles()).includes("Compliance");
  return (
    <div className="flex min-h-screen flex-col bg-slate-50">
      <header className="flex flex-wrap items-center gap-3 border-b border-slate-200 bg-white px-6 py-3">
        <h1 className="font-display text-base font-semibold text-slate-900">
          <Link href="/lighthouse" style={{ color: "inherit" }}>
            Lighthouse
          </Link>
        </h1>
        <div className="h-5 w-px bg-slate-200" />
        <span className="text-[13px] text-slate-500">Evidence</span>
      </header>
      {allowed ? <Evidence /> : <EvidenceRefused />}
    </div>
  );
}
