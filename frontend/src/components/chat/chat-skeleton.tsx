import { Skeleton } from "@/components/ui/skeleton";

/** Placeholder bubbles while a saved chat loads. */
export function ChatSkeleton() {
  return (
    <div className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 py-6" role="status" aria-label="Loading conversation">
      {[0, 1].map((i) => (
        <div key={i} className="flex flex-col gap-8">
          <Skeleton className="ml-auto h-10 w-2/5 rounded-3xl" />
          <div className="flex flex-col gap-2.5">
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-11/12" />
            <Skeleton className="h-4 w-3/5" />
          </div>
        </div>
      ))}
    </div>
  );
}
