import { Check, Copy } from "lucide-react";
import { useState } from "react";

interface CodeSnippetProps {
  title?: string;
  code: string;
}

export function CodeSnippet({ title, code }: CodeSnippetProps) {
  const [copied, setCopied] = useState(false);

  function handleCopy() {
    void navigator.clipboard?.writeText(code);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="code-snippet">
      <div className="code-snippet-header">
        <span>{title ?? "Command"}</span>
        <button
          type="button"
          className="btn btn-sm"
          onClick={handleCopy}
          aria-label="Copy snippet to clipboard"
        >
          {copied ? <Check size={14} /> : <Copy size={14} />}
          <span>{copied ? "Copied" : "Copy"}</span>
        </button>
      </div>
      <pre className="code-snippet-pre">{code}</pre>
    </div>
  );
}
