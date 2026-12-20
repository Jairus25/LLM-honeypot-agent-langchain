import React, { useEffect, useRef } from "react";

const GLYPHS = "アイウエオカキクケコサシスセソタチツテトナニヌネノ01234567890ABCDEFXYZ$#@&%<>/\\";

export default function MatrixRain({ intensity = 1 }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    const ctx = canvas.getContext("2d");
    let animationId;
    let columns = [];
    let fontSize = 15;
    let width = 0;
    let height = 0;

    const prefersReducedMotion = window.matchMedia(
      "(prefers-reduced-motion: reduce)"
    ).matches;

    function resize() {
      width = canvas.width = window.innerWidth;
      height = canvas.height = window.innerHeight;
      const cols = Math.floor(width / fontSize);
      columns = new Array(cols).fill(0).map(() => Math.random() * -100);
    }

    function draw() {
      ctx.fillStyle = "rgba(4, 7, 5, 0.08)";
      ctx.fillRect(0, 0, width, height);
      ctx.font = `${fontSize}px "Share Tech Mono", monospace`;

      for (let i = 0; i < columns.length; i++) {
        const text = GLYPHS[Math.floor(Math.random() * GLYPHS.length)];
        const x = i * fontSize;
        const y = columns[i] * fontSize;

        const isHead = Math.random() > 0.94;
        ctx.fillStyle = isHead ? "#c8ffe0" : "rgba(57, 255, 136, 0.55)";
        ctx.fillText(text, x, y);

        if (y > height && Math.random() > 0.975) {
          columns[i] = 0;
        } else {
          columns[i] += 0.6 * intensity;
        }
      }
      animationId = requestAnimationFrame(draw);
    }

    resize();
    window.addEventListener("resize", resize);

    if (!prefersReducedMotion) {
      animationId = requestAnimationFrame(draw);
    } else {
      ctx.fillStyle = "#040705";
      ctx.fillRect(0, 0, width, height);
    }

    return () => {
      cancelAnimationFrame(animationId);
      window.removeEventListener("resize", resize);
    };
  }, [intensity]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      className="fixed inset-0 -z-10 h-full w-full opacity-40"
    />
  );
}
