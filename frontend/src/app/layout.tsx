import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "SITEGUARD AI — Visual Intelligence Benchmark Lab",
  description: "Synthetic Industrial Visual Intelligence Benchmark & Multimodal Evaluation Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="antialiased min-h-screen bg-[#080c14] text-slate-100">
        {children}
      </body>
    </html>
  );
}
