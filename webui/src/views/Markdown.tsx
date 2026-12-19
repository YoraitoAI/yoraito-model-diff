import { Fragment } from "react";
import { Block, Inline, parseMarkdown } from "./parseMarkdown";

function Inlines({ parts }: { parts: Inline[] }) {
  return (
    <>
      {parts.map((p, i) =>
        p.t === "b" ? <strong key={i}>{p.v}</strong> : p.t === "code" ? <code key={i}>{p.v}</code> : <Fragment key={i}>{p.v}</Fragment>,
      )}
    </>
  );
}

function BlockView({ b }: { b: Block }) {
  switch (b.k) {
    case "h":
      return (
        <p className="md-h">
          <Inlines parts={b.inline} />
        </p>
      );
    case "ul":
    case "ol": {
      const List = b.k;
      return (
        <List className="md-list">
          {b.items.map((item, i) => (
            <li key={i}>
              <Inlines parts={item} />
            </li>
          ))}
        </List>
      );
    }
    case "table":
      return (
        <div className="md-table-wrap">
          <table className="md-table">
            <thead>
              <tr>
                {b.head.map((h, i) => (
                  <th key={i}>
                    <Inlines parts={h} />
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {b.rows.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, c) => (
                    <td key={c}>
                      <Inlines parts={cell} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
    default:
      return (
        <p className="md-p">
          {b.lines.map((line, i) => (
            <Fragment key={i}>
              {i > 0 && <br />}
              <Inlines parts={line} />
            </Fragment>
          ))}
        </p>
      );
  }
}

/** An assistant answer drawn as paragraphs, lists and tables (never as raw HTML). */
export default function Markdown({ text }: { text: string }) {
  return (
    <div className="md">
      {parseMarkdown(text).map((b, i) => (
        <BlockView key={i} b={b} />
      ))}
    </div>
  );
}
