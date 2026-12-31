"use client";

import { useState } from "react";

import { flash, useToast } from "@/components/Toast";

interface Demo {
  email: string;
  password: string;
  title: string;
  roles: string[];
}

export function LoginForm({ demos }: { demos: Demo[] }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { toast } = useToast();

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const r = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (r.ok) {
        const data = await r.json().catch(() => ({}));
        flash("success", `Signed in as ${data?.user?.name ?? email}.`);
        window.location.href = "/";
      } else {
        const limited = r.status === 429 ? (await r.json().catch(() => ({})))?.error : null;
        setError(limited ?? "Invalid email or password.");
        toast("error", limited ?? "Sign in failed. Check your email and password.");
        setBusy(false);
      }
    } catch {
      setError("Could not reach the service. Is the app running?");
      toast("error", "Could not reach the service. Is the app running?");
      setBusy(false);
    }
  }

  function fill(d: Demo) {
    setEmail(d.email);
    setPassword(d.password);
    setError(null);
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-sidebar px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-7 flex items-center gap-3">
          <svg width="30" height="30" viewBox="0 0 28 28" fill="none" aria-hidden="true">
            <path d="M14 1L16.2 11.8 27 14 16.2 16.2 14 27 11.8 16.2 1 14 11.8 11.8z" fill="#2563EB" />
          </svg>
          <div>
            <div className="font-display text-[15px] font-bold tracking-[0.5px] text-white">NORTHSTAR</div>
            <div className="mt-0.5 text-[11px] tracking-[1.8px] text-slate-500">INTELLIGENCE</div>
          </div>
        </div>

        <div className="rounded-xl border border-white/10 bg-white p-6 shadow-2xl">
          <h1 className="font-display text-[18px] font-semibold text-slate-900">Sign in</h1>
          <p className="mt-1 text-[13px] text-slate-500">Access is governed by your entitlements.</p>

          <form onSubmit={submit} className="mt-5 flex flex-col gap-3">
            <div>
              <label htmlFor="email" className="mb-1 block text-[11px] font-medium text-slate-500">Email</label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                required
              />
            </div>
            <div>
              <label htmlFor="password" className="mb-1 block text-[11px] font-medium text-slate-500">Password</label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[13px] text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-blue-500"
                required
              />
            </div>
            {error && (
              <p role="alert" className="rounded-md bg-red-50 px-3 py-2 text-[12px] text-red-600">{error}</p>
            )}
            <button
              type="submit"
              disabled={busy || !email || !password}
              className="mt-1 rounded-md bg-blue-600 px-4 py-2.5 text-[13px] font-medium text-white hover:bg-blue-700 focus-visible:ring-2 focus-visible:ring-blue-600 disabled:opacity-50"
            >
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-6 border-t border-slate-100 pt-4">
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-[0.5px] text-slate-500">
              Demo accounts (local only) - click to fill
            </div>
            <div className="flex flex-col gap-1.5">
              {demos.map((d) => (
                <button
                  key={d.email}
                  type="button"
                  onClick={() => fill(d)}
                  className="flex items-center justify-between rounded-md border border-slate-200 px-3 py-2 text-left hover:bg-slate-50"
                >
                  <span className="min-w-0">
                    <span className="block truncate font-mono text-[11px] text-slate-700">{d.email}</span>
                    <span className="block text-[11px] text-slate-500">{d.title}</span>
                  </span>
                  <span className="flex flex-shrink-0 gap-1">
                    {d.roles.length > 2 ? (
                      <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">
                        {d.roles.length} entitlements
                      </span>
                    ) : (
                      d.roles.map((r) => (
                        <span key={r} className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-600">{r}</span>
                      ))
                    )}
                  </span>
                </button>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-slate-500">
              Each account carries different entitlements, so you can see RBAC change what the platform returns.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
