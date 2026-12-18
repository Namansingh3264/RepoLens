import React, { useEffect, useRef } from 'react';

// Orthographic projection of a toroidal lens. Depth controls the wire brightness.
export default function LensFigure() {
  const canvas = useRef(null);
  useEffect(() => {
    const element = canvas.current;
    const paint = () => {
      const width = element.clientWidth;
      const height = element.clientHeight;
      const scale = Math.min(window.devicePixelRatio || 1, 2);
      element.width = Math.round(width * scale);
      element.height = Math.round(height * scale);
      const ctx = element.getContext('2d');
      if (!ctx) return;
      ctx.scale(scale, scale);
      const radius = Math.min(width, height) * 0.335;
      const point = (u, v) => {
        const r = 1 + 0.42 * Math.cos(v);
        const x = r * Math.cos(u);
        const y = r * Math.sin(u);
        const z = 0.42 * Math.sin(v);
        const tilt = y * 0.48 - z * 0.88;
        return [width / 2 + (x * 0.84 + tilt * 0.54) * radius,
          height / 2 + (tilt * 0.84 - x * 0.54) * radius, y * 0.88 + z * 0.48];
      };
      const tau = Math.PI * 2;
      const lines = [];
      for (let u = 0; u < 110; u++) {
        for (let v = 0; v < 38; v++) {
          const a = point(tau * u / 110, tau * v / 38);
          const b = point(tau * u / 110, tau * (v + 1) / 38);
          const c = point(tau * (u + 1) / 110, tau * v / 38);
          lines.push([a,b,c]);
        }
      }
      lines.sort((a,b) => a[0][2] - b[0][2]);
      for (const [a,b,c] of lines) {
        const depth = (a[2] + 1.45) / 2.9;
        ctx.strokeStyle = `hsla(${246 + 25 * depth}, 92%, ${28 + 55 * depth}%, ${0.18 + 0.79 * depth})`;
        ctx.lineWidth = 0.8;
        ctx.beginPath();
        ctx.moveTo(b[0], b[1]);
        ctx.lineTo(a[0], a[1]);
        ctx.lineTo(c[0], c[1]);
        ctx.stroke();
      }
    };
    const resize = new ResizeObserver(paint);
    resize.observe(element);
    return () => resize.disconnect();
  }, []);
  return <canvas ref={canvas} className="lens-figure" aria-label="Violet wireframe projection of a lens" role="img" />;
}
