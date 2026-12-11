import { Children, cloneElement, isValidElement, type ReactElement, type ReactNode } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { splitTbc } from "@/lib/markdown/parse";

function highlight(children: ReactNode): ReactNode {
  return Children.map(children, (child) => {
    if (typeof child === "string") {
      const pieces = splitTbc(child);
      if (pieces.length === 1 && !pieces[0]!.tbc) return child;
      return pieces.map((p, i) =>
        p.tbc ? (
          <mark key={i} className="tbc bg-transparent">
            {p.text}
          </mark>
        ) : (
          p.text
        ),
      );
    }
    if (isValidElement<{ children?: ReactNode }>(child) && child.props.children !== undefined) {
      return cloneElement(child as ReactElement<{ children?: ReactNode }>, undefined, highlight(child.props.children));
    }
    return child;
  });
}

const tags = ["p", "li", "td", "th", "h1", "h2", "h3", "h4", "strong", "em"] as const;

const components: Components = Object.fromEntries(
  tags.map((Tag) => [
    Tag,
    ({ node: _node, children, ...rest }: { node?: unknown; children?: ReactNode }) => (
      <Tag {...rest}>{highlight(children)}</Tag>
    ),
  ]),
);

components.table = ({ children }) => (
  <div className="overflow-x-auto">
    <table>{children}</table>
  </div>
);

export function MinutesView({ markdown }: { markdown: string }) {
  return (
    <article className="minutes">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {markdown}
      </ReactMarkdown>
    </article>
  );
}
