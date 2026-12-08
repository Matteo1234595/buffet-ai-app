import type { Metadata } from "next";
import "./globals.css";

// No title here: each page renders its own <title> (PageHeader, login), which React 19
// hoists to <head>; a metadata title would come first and win (WCAG 2.4.2).
export const metadata: Metadata = {
  description: "Forge OS: analisi e pianificazione finanziaria d'impresa",
};

// Applies the saved theme before the first paint (no flash). A constant: it carries no
// data and reads only the display preference; its hash goes in the CSP with M7.
const THEME_SCRIPT =
  'try{var t=localStorage.getItem("forge-theme");if(t==="light"||t==="dark")document.documentElement.dataset.theme=t}catch(e){}';

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="it" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
