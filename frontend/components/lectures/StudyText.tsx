import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import "katex/dist/katex.min.css";

/** Render coursework without evaluating embedded HTML or loading remote media. */
export default function StudyText({ text }: { text: string }) {
  return (
    <div className="study-text max-w-prose">
      <Markdown
        skipHtml
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[[rehypeKatex, { trust: false, maxExpand: 500, maxSize: 12, strict: "ignore" }]]}
        components={{
          img: ({alt}) => <span>{alt || "Image omitted"}</span>,
          a: ({children, href}) => href && /^(https?:\/\/|#)/i.test(href)
            ? <a href={href} rel="noreferrer" className="text-primary underline">{children}</a>
            : <span>{children}</span>,
          table: ({children}) => <div className="overflow-x-auto"><table>{children}</table></div>,
        }}
      >{text}</Markdown>
    </div>
  );
}
