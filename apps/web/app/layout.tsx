import type { Metadata } from "next";
import localFont from "next/font/local";

import "./globals.css";
import { Sidebar } from "@/components/Sidebar";
import { ToastProvider } from "@/components/Toast";
import { getSession } from "@/lib/auth";

// The fonts live in this repo so a build never depends on Google Fonts. They are the Latin files Google
// serves, one variable file per family; each licence sits next to its font.
const inter = localFont({
  src: "./fonts/inter-latin.woff2",
  weight: "100 900",
  variable: "--font-inter",
  display: "swap",
});
const grotesk = localFont({
  src: "./fonts/space-grotesk-latin.woff2",
  weight: "500 700",
  variable: "--font-grotesk",
  display: "swap",
});
const jetbrains = localFont({
  src: "./fonts/jetbrains-mono-latin.woff2",
  weight: "100 800",
  variable: "--font-jetbrains",
  display: "swap",
  adjustFontFallback: false,
});

export const metadata: Metadata = {
  title: "NorthStar Intelligence",
  description: "Governed 3-pillar banking AI platform (Harbour, Lighthouse, Navigator).",
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const session = await getSession();
  return (
    <html lang="en" className={`${inter.variable} ${grotesk.variable} ${jetbrains.variable}`}>
      <body>
        <ToastProvider>
          {session ? (
            <div className="flex min-h-screen bg-slate-50">
              <Sidebar user={{ name: session.name, email: session.email, roles: session.roles }} />
              <div className="flex min-w-0 flex-1 flex-col">{children}</div>
            </div>
          ) : (
            children
          )}
        </ToastProvider>
      </body>
    </html>
  );
}
