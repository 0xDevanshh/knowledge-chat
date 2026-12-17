import { memo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import { CodeBlock } from "@/components/chat/code-block";
import { cn } from "@/lib/utils";

/** Just enough of a hast node to read a code block's language and text. */
interface HastNode {
  type: string;
  value?: string;
  tagName?: string;
  properties?: { className?: unknown };
  children?: HastNode[];
}

function hastText(node: HastNode | undefined): string {
  if (!node) return "";
  if (node.type === "text") return node.value ?? "";
  return (node.children ?? []).map(hastText).join("");
}

function codeLanguage(code: HastNode | undefined): string | null {
  const classes = code?.properties?.className;
  if (!Array.isArray(classes)) return null;
  for (const c of classes) {
    const match = /^language-(.+)$/.exec(String(c));
    if (match) return match[1];
  }
  return null;
}

/** Drop react-markdown's `node` (it must not reach the DOM) and merge our classes
 *  with any it passes, e.g. `language-ts` on fenced code. */
function md<P extends { node?: unknown; className?: string }>(props: P, className: string) {
  const { node, ...rest } = props;
  void node;
  return { ...rest, className: cn(className, props.className) };
}

// Tailwind classes per element instead of a typography plugin, so every style
// comes from the theme tokens. Raw HTML in answers is never rendered:
// react-markdown escapes it unless rehype-raw is added, which it isn't.
const components: Components = {
  p: (props) => <p {...md(props, "my-3 first:mt-0 last:mb-0")} />,
  strong: (props) => <strong {...md(props, "font-semibold")} />,
  h1: (props) => <h1 {...md(props, "mt-6 mb-3 text-2xl font-semibold first:mt-0")} />,
  h2: (props) => <h2 {...md(props, "mt-6 mb-3 text-xl font-semibold first:mt-0")} />,
  h3: (props) => <h3 {...md(props, "mt-5 mb-2 text-lg font-semibold first:mt-0")} />,
  h4: (props) => <h4 {...md(props, "mt-4 mb-2 font-semibold first:mt-0")} />,
  ul: (props) => <ul {...md(props, "my-3 list-disc space-y-1.5 pl-6 marker:text-muted-foreground")} />,
  ol: (props) => <ol {...md(props, "my-3 list-decimal space-y-1.5 pl-6 marker:text-muted-foreground")} />,
  li: (props) => <li {...md(props, "pl-1 [&>ol]:my-1.5 [&>ul]:my-1.5")} />,
  blockquote: (props) => <blockquote {...md(props, "my-3 border-l-2 border-muted-foreground/40 pl-4 text-muted-foreground")} />,
  hr: (props) => <hr {...md(props, "my-6 border-border")} />,
  // Web links open in a new tab; mailto:/tel: (GFM autolinks emails) stay as-is.
  a: (props) => {
    const external = /^https?:\/\//i.test(props.href ?? "");
    return (
      <a
        {...md(props, "font-medium underline decoration-muted-foreground/50 underline-offset-2 hover:decoration-foreground")}
        {...(external ? { target: "_blank", rel: "noopener noreferrer" } : {})}
      />
    );
  },
  // Inline code. Code inside <pre> is restyled by the `pre` rule below.
  code: (props) => <code {...md(props, "rounded-md bg-muted px-1.5 py-0.5 font-mono text-[0.875em]")} />,
  // Fenced code: header with language + copy; the code scrolls inside its own box.
  pre: ({ node, children }) => {
    const code = (node as HastNode | undefined)?.children?.find((c) => c.tagName === "code");
    return (
      <CodeBlock
        language={codeLanguage(code)}
        code={hastText(code).replace(/\n$/, "")}
        className="overflow-x-auto p-4 font-mono text-sm leading-relaxed [overflow-wrap:normal] [&_code]:bg-transparent [&_code]:p-0 [&_code]:text-[length:inherit]"
      >
        {children}
      </CodeBlock>
    );
  },
  // Wide tables scroll inside their own box; cells don't break words.
  table: (props) => (
    <div className="my-4 max-w-full overflow-x-auto" data-slot="table-scroll">
      {/* w-max: columns keep their natural width (the box scrolls) instead of
          squeezing long text to one word per line on narrow screens. */}
      <table {...md(props, "w-max min-w-full border-collapse text-sm [overflow-wrap:normal]")} />
    </div>
  ),
  th: (props) => <th {...md(props, "max-w-80 border-b border-border px-3 py-2 text-left font-semibold")} />,
  td: (props) => <td {...md(props, "max-w-80 border-b border-border/60 px-3 py-2 align-top")} />,
};

export const Markdown = memo(function Markdown({ children }: { children: string }) {
  return (
    // overflow-wrap:anywhere: long words and URLs wrap instead of widening the page.
    <div className="min-w-0 text-base leading-7 [overflow-wrap:anywhere]">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {children}
      </ReactMarkdown>
    </div>
  );
});
