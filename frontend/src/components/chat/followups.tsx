import { CornerDownRightIcon } from "lucide-react";

interface FollowupsProps {
  questions: string[];
  onSelect: (question: string) => void;
}

export function Followups({ questions, onSelect }: FollowupsProps) {
  if (questions.length === 0) return null;
  return (
    <ul
      aria-label="Suggested follow-up questions"
      className="flex flex-col gap-0.5 motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-1 motion-safe:duration-300"
    >
      {questions.map((q) => (
        <li key={q}>
          <button
            type="button"
            onClick={() => onSelect(q)}
            className="flex w-full items-start gap-2.5 rounded-xl px-3 py-2 text-left text-sm transition-colors outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring"
          >
            <CornerDownRightIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
            <span>{q}</span>
          </button>
        </li>
      ))}
    </ul>
  );
}
