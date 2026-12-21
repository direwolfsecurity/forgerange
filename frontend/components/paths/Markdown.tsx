// components/paths/Markdown.tsx
//
// A small, safe Markdown reader for path documents (tier guides). It builds
// React elements only: no raw HTML is ever inserted, so a document cannot run
// script. It knows what the guides use: headings, paragraphs, lists, block
// quotes, code blocks, tables, **bold**, *italic*, `code` and [links](...).
// A link to another document of the same path ("tier-03-front-page.md")
// opens it in place through onDoc; web links open in a new tab; anything
// else shows as plain text.

import type { ReactNode } from "react";

type Props = {
  text: string;
  /** Doc file name -> step or guide id, for links between documents. */
  docFiles?: Record<string, string>;
  onDoc?: (docId: string) => void;
};

type Block =
  | { kind: "heading"; level: number; text: string }
  | { kind: "para"; text: string }
  | { kind: "quote"; text: string }
  | { kind: "code"; text: string }
  | { kind: "list"; ordered: boolean; items: string[] }
  | { kind: "table"; head: string[]; rows: string[][] }
  | { kind: "rule" };

const LIST_ITEM = /^\s*([-*+]|\d+[.)])\s+(.*)$/;
const TABLE_RULE = /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/;

function cells(line: string): string[] {
  let row = line.trim();
  if (row.startsWith("|")) row = row.slice(1);
  if (row.endsWith("|")) row = row.slice(0, -1);
  return row.split("|").map((c) => c.trim());
}

/** Split the document into blocks. */
export function parseBlocks(text: string): Block[] {
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (line.trim() === "") {
      i++;
      continue;
    }
    if (line.trimStart().startsWith("```")) {
      const body: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trimStart().startsWith("```")) body.push(lines[i++]);
      i++; // the closing fence
      blocks.push({ kind: "code", text: body.join("\n") });
      continue;
    }
    const heading = /^(#{1,6})\s+(.*)$/.exec(line);
    if (heading) {
      blocks.push({ kind: "heading", level: heading[1].length, text: heading[2].trim() });
      i++;
      continue;
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      blocks.push({ kind: "rule" });
      i++;
      continue;
    }
    if (line.trimStart().startsWith("|") && i + 1 < lines.length && TABLE_RULE.test(lines[i + 1])) {
      const head = cells(line);
      const rows: string[][] = [];
      i += 2;
      while (i < lines.length && lines[i].trimStart().startsWith("|")) rows.push(cells(lines[i++]));
      blocks.push({ kind: "table", head, rows });
      continue;
    }
    if (line.trimStart().startsWith(">")) {
      const body: string[] = [];
      while (i < lines.length && lines[i].trimStart().startsWith(">")) {
        body.push(lines[i++].trimStart().replace(/^>\s?/, ""));
      }
      blocks.push({ kind: "quote", text: body.join(" ") });
      continue;
    }
    const first = LIST_ITEM.exec(line);
    if (first) {
      const ordered = /\d/.test(first[1]);
      const items: string[] = [];
      while (i < lines.length && lines[i].trim() !== "") {
        const item = LIST_ITEM.exec(lines[i]);
        if (item) items.push(item[2]);
        else if (items.length) items[items.length - 1] += " " + lines[i].trim(); // a wrapped line
        i++;
      }
      blocks.push({ kind: "list", ordered, items });
      continue;
    }
    const body: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() !== "" &&
      !/^(#{1,6})\s/.test(lines[i]) &&
      !lines[i].trimStart().startsWith("```") &&
      !LIST_ITEM.test(lines[i]) &&
      !lines[i].trimStart().startsWith(">")
    ) {
      body.push(lines[i++].trim());
    }
    blocks.push({ kind: "para", text: body.join(" ") });
  }
  return blocks;
}

const INLINE = /(`[^`]+`)|(\*\*[^*]+\*\*)|(\*[^*\s][^*]*\*)|(\[[^\]]+\]\([^)\s]+\))/;

function Inline({ text, docFiles, onDoc }: { text: string } & Omit<Props, "text">): ReactNode {
  const out: ReactNode[] = [];
  let rest = text;
  let n = 0;
  while (rest) {
    const m = INLINE.exec(rest);
    if (!m) {
      out.push(rest);
      break;
    }
    if (m.index > 0) out.push(rest.slice(0, m.index));
    const token = m[0];
    const key = n++;
    if (m[1]) {
      out.push(
        <code key={key} className="rounded-sm bg-comp-panel-alt px-1 font-comp-mono text-[0.9em]">
          {token.slice(1, -1)}
        </code>,
      );
    } else if (m[2]) {
      out.push(<strong key={key}>{token.slice(2, -2)}</strong>);
    } else if (m[3]) {
      out.push(<em key={key}>{token.slice(1, -1)}</em>);
    } else {
      const link = /^\[([^\]]+)\]\(([^)\s]+)\)$/.exec(token)!;
      out.push(<DocLink key={key} label={link[1]} href={link[2]} docFiles={docFiles} onDoc={onDoc} />);
    }
    rest = rest.slice(m.index + token.length);
  }
  return <>{out}</>;
}

function DocLink({ label, href, docFiles, onDoc }: { label: string; href: string } & Omit<Props, "text">) {
  const file = href.split("#")[0].split("/").pop() ?? "";
  const docId = docFiles?.[file];
  if (docId && onDoc) {
    return (
      <button type="button" className="text-comp-telemetry underline" onClick={() => onDoc(docId)}>
        {label}
      </button>
    );
  }
  if (/^https?:\/\//i.test(href)) {
    return (
      <a href={href} target="_blank" rel="noopener noreferrer" className="text-comp-telemetry underline">
        {label}
      </a>
    );
  }
  return <span>{label}</span>;
}

// A build task's line, "**S1. Make the container.**" (the same rule as
// app/services/paths/progress.py TASK). It gets an id, so the step list
// can jump to it.
const TASK_LINE = /^\*\*([A-Z]{1,2}[0-9]{1,2})\.\s/;

/** The element id of a build task in the guide, "task-S1". */
export function taskAnchor(taskId: string): string {
  return `task-${taskId}`;
}

const HEADING_CLASS: Record<number, string> = {
  1: "text-2xl font-semibold mt-2",
  2: "text-xl font-semibold mt-6 border-b border-comp-line pb-1",
  3: "text-lg font-semibold mt-4",
};

export function Markdown({ text, docFiles, onDoc }: Props) {
  const links = { docFiles, onDoc };
  return (
    <div className="flex flex-col gap-3 leading-relaxed">
      {parseBlocks(text).map((b, i) => {
        switch (b.kind) {
          case "heading":
            return (
              <div key={i} role="heading" aria-level={b.level} className={HEADING_CLASS[b.level] ?? "font-semibold mt-3"}>
                <Inline text={b.text} {...links} />
              </div>
            );
          case "para": {
            const task = TASK_LINE.exec(b.text);
            return (
              <p
                key={i}
                id={task ? taskAnchor(task[1]) : undefined}
                className={task ? "scroll-mt-4 rounded-sm transition-shadow" : undefined}
              >
                <Inline text={b.text} {...links} />
              </p>
            );
          }
          case "quote":
            return (
              <blockquote key={i} className="border-l-2 border-comp-signal pl-3 italic text-comp-text-dim">
                <Inline text={b.text} {...links} />
              </blockquote>
            );
          case "code":
            return (
              <pre key={i} className="overflow-x-auto rounded-sm bg-comp-panel-alt p-3 font-comp-mono text-sm">
                {b.text}
              </pre>
            );
          case "rule":
            return <hr key={i} className="border-comp-line" />;
          case "list": {
            const items = b.items.map((item, j) => (
              <li key={j}>
                <Inline text={item} {...links} />
              </li>
            ));
            return b.ordered ? (
              <ol key={i} className="list-decimal pl-6">{items}</ol>
            ) : (
              <ul key={i} className="list-disc pl-6">{items}</ul>
            );
          }
          case "table":
            return (
              <div key={i} className="overflow-x-auto">
                <table className="w-full border-collapse text-sm">
                  <thead className={b.head.every((h) => h === "") ? "hidden" : undefined}>
                    <tr>
                      {b.head.map((h, j) => (
                        <th key={j} className="border border-comp-line px-2 py-1 text-left">
                          <Inline text={h} {...links} />
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, r) => (
                      <tr key={r}>
                        {row.map((c, j) => (
                          <td key={j} className="border border-comp-line px-2 py-1 align-top">
                            <Inline text={c} {...links} />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
        }
      })}
    </div>
  );
}
