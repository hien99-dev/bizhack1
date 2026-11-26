import type { Metadata, Viewport } from "next"
import { Inter, JetBrains_Mono } from "next/font/google"

import { Providers } from "@/components/app/providers"

import "./globals.css"

// Inter covers Latin (+ext), Cyrillic and Greek: Serbian/Macedonian/Bulgarian/Greek org names and
// evidence quotes render in the UI font instead of a fallback.
const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin", "latin-ext", "cyrillic", "cyrillic-ext", "greek"],
  display: "swap",
})

const mono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin", "latin-ext", "cyrillic", "greek"],
  display: "swap",
})

export const metadata: Metadata = {
  title: { default: "BizHack", template: "%s · BizHack" },
  description: "Lead generation console for Balkan organisations",
  applicationName: "BizHack",
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#ffffff" },
    { media: "(prefers-color-scheme: dark)", color: "#0a0a0a" },
  ],
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning className={`${inter.variable} ${mono.variable}`}>
      <body className="min-h-svh bg-background font-sans text-foreground antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  )
}
