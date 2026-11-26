import type { Metadata } from "next"

import { KeyboardShortcutsList } from "@/components/app/app-shell-shortcuts"
import { AppearanceCard } from "@/components/settings/appearance-card"
import { GeneralSettingsForm } from "@/components/settings/general-form"
import { getDataSource } from "@/lib/data"

export const metadata: Metadata = { title: "General settings" }

export default async function GeneralSettingsPage() {
  const settings = await getDataSource().getAppSettings()
  return (
    <div className="flex flex-col gap-6">
      <GeneralSettingsForm settings={settings} />
      <AppearanceCard />
      <section aria-labelledby="shortcuts-title" className="flex flex-col gap-4 rounded-xl border bg-card p-5">
        <div className="flex flex-col gap-0.5">
          <h2 id="shortcuts-title" className="text-section-title">
            Keyboard shortcuts
          </h2>
          <p className="text-sm text-muted-foreground">Press ? anywhere to see this list. Shortcuts pause while you type in a field.</p>
        </div>
        <KeyboardShortcutsList />
      </section>
    </div>
  )
}
