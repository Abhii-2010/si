import { useState } from "react";

function renderInline(text) {
  const tokens = [];
  const regex = /(`[^`]+`|\*\*[^*]+\*\*|https?:\/\/[^\s)]+)/g;
  let lastIndex = 0;
  let match;
  let key = 0;

  while ((match = regex.exec(text)) !== null) {
    if (match.index > lastIndex) {
      tokens.push(text.slice(lastIndex, match.index));
    }
    const token = match[0];
    if (token.startsWith("`") && token.endsWith("`")) {
      tokens.push(
        <code key={key++} className="si-inline-code">
          {token.slice(1, -1)}
        </code>
      );
    } else if (token.startsWith("**") && token.endsWith("**")) {
      tokens.push(<strong key={key++}>{token.slice(2, -2)}</strong>);
    } else if (token.startsWith("http://") || token.startsWith("https://")) {
      tokens.push(
        <a
          key={key++}
          href={token}
          target="_blank"
          rel="noopener noreferrer"
          className="si-md-link"
        >
          {token}
        </a>
      );
    }
    lastIndex = regex.lastIndex;
  }

  if (lastIndex < text.length) {
    tokens.push(text.slice(lastIndex));
  }
  return tokens;
}

function CodeBlock({ lang, code }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1600);
    } catch {
      /* clipboard blocked */
    }
  };

  return (
    <div className="si-code-block">
      <div className="si-code-header">
        <span>{lang || "code"}</span>
        <button type="button" className="si-copy-btn" onClick={handleCopy}>
          {copied ? "COPIED" : "COPY"}
        </button>
      </div>
      <pre>
        <code>{code}</code>
      </pre>
    </div>
  );
}

export default function MarkdownView({ text = "" }) {
  if (!text) return null;

  const segments = [];
  const fenceRegex = /```([a-zA-Z0-9_-]*)\n([\s\S]*?)```/g;
  let lastIdx = 0;
  let match;

  while ((match = fenceRegex.exec(text)) !== null) {
    if (match.index > lastIdx) {
      segments.push({ type: "text", content: text.slice(lastIdx, match.index) });
    }
    segments.push({ type: "code", lang: match[1], content: match[2].trimEnd() });
    lastIdx = fenceRegex.lastIndex;
  }
  if (lastIdx < text.length) {
    segments.push({ type: "text", content: text.slice(lastIdx) });
  }

  return (
    <div className="si-markdown">
      {segments.map((seg, idx) => {
        if (seg.type === "code") {
          return <CodeBlock key={idx} lang={seg.lang} code={seg.content} />;
        }

        const lines = seg.content.split("\n");
        const elements = [];
        let listItems = [];

        const flushList = (keyPrefix) => {
          if (listItems.length > 0) {
            elements.push(
              <ul key={`${keyPrefix}-ul`} className="si-md-list">
                {listItems.map((item, i) => (
                  <li key={i}>{renderInline(item)}</li>
                ))}
              </ul>
            );
            listItems = [];
          }
        };

        lines.forEach((rawLine, lineIdx) => {
          const line = rawLine.trimEnd();
          const trimmed = line.trim();

          if (!trimmed) {
            flushList(`${idx}-${lineIdx}`);
            return;
          }
          if (/^---+$/.test(trimmed)) {
            flushList(`${idx}-${lineIdx}`);
            elements.push(<hr key={`${idx}-${lineIdx}`} className="si-md-hr" />);
            return;
          }
          const headingMatch = trimmed.match(/^(#{1,3})\s+(.*)$/);
          if (headingMatch) {
            flushList(`${idx}-${lineIdx}`);
            elements.push(
              <h4 key={`${idx}-${lineIdx}`} className={`si-md-h${headingMatch[1].length}`}>
                {renderInline(headingMatch[2])}
              </h4>
            );
            return;
          }
          const bulletMatch = trimmed.match(/^(?:[-*•]|\d+\.)\s+(.*)$/);
          if (bulletMatch) {
            listItems.push(bulletMatch[1]);
            return;
          }

          flushList(`${idx}-${lineIdx}`);
          elements.push(
            <p key={`${idx}-${lineIdx}`} className="si-md-p">
              {renderInline(trimmed)}
            </p>
          );
        });

        flushList(`${idx}-end`);
        return <div key={idx}>{elements}</div>;
      })}
    </div>
  );
}
