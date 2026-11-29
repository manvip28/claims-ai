import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ClaimLens AI — TPA Cashless Adjudication & Customer Policy Shield",
  description:
    "Neuro-symbolic Indian health insurance pre-auth, discharge triage, and policyholder fine-print X-ray powered by Gemini 4 and Gemini Decision 1.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-canvas text-ink antialiased">{children}</body>
    </html>
  );
}
