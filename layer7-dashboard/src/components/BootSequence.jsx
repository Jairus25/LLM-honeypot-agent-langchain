import React, { useEffect, useState } from "react";

const LINES = [
  "layer7-console v2.1 :: cold boot",
  "verifying ingress handshake ......... ok",
  "loading persona kernels (12) ........ ok",
  "mounting threat-intel volumes ....... ok",
  "establishing secure tty ............. ok",
  "awaiting operator credentials",
];

export default function BootSequence({ onDone }) {
  const [lineIndex, setLineIndex] = useState(0);
  const [charIndex, setCharIndex] = useState(0);
  const [finished, setFinished] = useState(false);

  useEffect(() => {
    if (finished) return;
    if (lineIndex >= LINES.length) {
      const t = setTimeout(() => {
        setFinished(true);
        onDone?.();
      }, 350);
      return () => clearTimeout(t);
    }
    const currentLine = LINES[lineIndex];
    if (charIndex < currentLine.length) {
      const t = setTimeout(() => setCharIndex((c) => c + 1), 10 + Math.random() * 18);
      return () => clearTimeout(t);
    }
    const t = setTimeout(() => {
      setLineIndex((l) => l + 1);
      setCharIndex(0);
    }, 120);
    return () => clearTimeout(t);
  }, [lineIndex, charIndex, finished, onDone]);

  return (
    <div className="font-mono text-[13px] leading-relaxed text-neon-dim">
      {LINES.slice(0, lineIndex).map((line, i) => (
        <p key={i} className="text-ink-dim">
          <span className="text-neon">$</span> {line}
        </p>
      ))}
      {lineIndex < LINES.length && (
        <p className="text-ink-dim">
          <span className="text-neon">$</span> {LINES[lineIndex].slice(0, charIndex)}
          <span className="animate-caret text-neon-bright">▌</span>
        </p>
      )}
    </div>
  );
}
