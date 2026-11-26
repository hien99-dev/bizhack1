import { PageContainer, PageHeader } from "@/components/app/page-header"
import { SettingsTabs } from "@/components/settings/settings-tabs"

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  return (
    <PageContainer>
      <div className="flex flex-col gap-4">
        <PageHeader title="Settings" description="Provider and model routing, budgets and workspace defaults. Changes apply to the next pipeline call." />
        <SettingsTabs />
      </div>
      {children}
    </PageContainer>
  )
}
