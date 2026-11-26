import { CardSkeleton, LoadingStatus } from "@/components/app/skeletons"

export default function Loading() {
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <LoadingStatus label="Loading spec" />
      <div className="flex flex-col gap-4 lg:col-span-2">
        <CardSkeleton lines={7} />
        <CardSkeleton lines={6} />
        <CardSkeleton lines={5} />
      </div>
      <div className="flex flex-col gap-4">
        <CardSkeleton lines={3} />
        <CardSkeleton lines={7} />
      </div>
    </div>
  )
}
