import React from "react";
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";

const inter = Inter({
  subsets: ["latin", "vietnamese"],
  variable: "--font-inter",
  display: "swap",
});
import "./excavation.css";
import "./polish.css";
import "./motion.css";
import "./overview.css";
import "./components/chat/theme.css";
import Header from "./components/Header";
import Footer from "./components/Footer";
import { ChatProvider } from "./components/ChatProvider";
import { I18nProvider } from "../lib/i18n";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "AI Codebase Archaeologist",
  description: "Evidence-first repository intelligence",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const supportEmail = process.env.SUPPORT_EMAIL?.trim() || "";
  const supportPhone = process.env.SUPPORT_PHONE?.trim() || "";
  const supportGithub = process.env.SUPPORT_GITHUB?.trim() || "";
  const socials = {
    facebook: process.env.SOCIAL_FACEBOOK?.trim() || "",
    linkedin: process.env.SOCIAL_LINKEDIN?.trim() || "",
    youtube: process.env.SOCIAL_YOUTUBE?.trim() || "",
    x: process.env.SOCIAL_X?.trim() || "",
  };

  return (
    <html lang="en" className={inter.variable} suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `
              try {
                const theme = localStorage.getItem('theme');
                if (theme === 'dark' || (!theme && window.matchMedia('(prefers-color-scheme: dark)').matches)) {
                  document.documentElement.classList.add('dark');
                } else {
                  document.documentElement.classList.remove('dark');
                }
              } catch (_) {}
            `,
          }}
        />
      </head>
      <body>
        <I18nProvider>
          <ChatProvider>
            <Header />
            <main id="main-content" tabIndex={-1}>{children}</main>
            <Footer email={supportEmail} phone={supportPhone} github={supportGithub} socials={socials} />
          </ChatProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
