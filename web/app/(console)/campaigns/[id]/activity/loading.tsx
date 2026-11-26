import { CardSkeleton, LoadingStatus, TableSkeleton } from "@/components/app/skeletons"

export default function Loading() {
  return (
    <div className="flex flex-col gap-4">
      <LoadingStatus label="Loading activity" />
      <TableSkeleton rows={8} columns={8} />
      <CardSkeleton lines={8} />
    </div>
  )
}
