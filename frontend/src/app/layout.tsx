import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Forge OS — AI CFO",
  description: "Forge OS: analisi e pianificazione finanziaria d'impresa",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="it">
      <body>{children}</body>
    </html>
  );
}
