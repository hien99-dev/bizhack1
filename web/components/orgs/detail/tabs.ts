export const ORG_TABS = ["overview", "evidence", "pages", "people", "sources"] as const
export type OrgTab = (typeof ORG_TABS)[number]

export function isOrgTab(v: string | undefined): v is OrgTab {
  return ORG_TABS.includes(v as OrgTab)
}
