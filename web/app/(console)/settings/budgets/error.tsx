"use client"

import { RouteError, type RouteErrorProps } from "@/components/app/route-error"

export default function Error(props: RouteErrorProps) {
  return <RouteError {...props} title="Budgets settings failed to load" contained={false} />
}
