import { useEffect, useRef } from "react";

export function Logo() {
  return (
    <div className="logo flex items-center gap-2">
      <svg
        aria-hidden="true"
        width="39"
        height="38"
        viewBox="0 0 40 38"
        fill="currentColor"
      >
        {[0, 1, 2, 3].map((n) => (
          <rect
            key={n}
            x={7 + n * 9}
            y={22 - n * 6}
            width="6.5"
            height={11 + n * 6}
            rx="3.25"
            transform="skewX(-11)"
          />
        ))}
      </svg>
      <span>
        Signal<span>IQ</span>
      </span>
    </div>
  );
}

// Render an original point cloud and contour lines at the display's resolution.
export function Signal() {
  const ref = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = ref.current!;
    const ctx = el.getContext("2d")!;
    function draw() {
      const w = el.clientWidth,
        h = el.clientHeight;
      if (!w || !h) return;
      const d = Math.min(2, window.devicePixelRatio);
      el.width = w * d;
      el.height = h * d;
      ctx.scale((w * d) / 800, (h * d) / 650);
      let seed = 78;
      function rand() {
        seed = (seed * 16807) % 2147483647;
        return seed / 2147483647;
      }
      for (let i = 0; i < 900; i++) {
        ctx.fillStyle = "rgba(103,231,234," + rand() * 0.47 + ")";
        ctx.fillRect(rand() * 800, rand() * 650, 1.5, 1.5);
      }
      function height(x: number, t: number) {
        const wave = Math.sin(x / 136 + t * 3.6 - 0.6);
        return (
          327 +
          175 * t +
          wave * (112 - t * 37) +
          Math.cos(x / 79 - t * 3) * 42 -
          62 * Math.sin(t * 4 + x / 244)
        );
      }
      function glow(x: number, y: number, r: number, color: string) {
        const g = ctx.createRadialGradient(x, y, 0, x, y, r);
        g.addColorStop(0, color);
        g.addColorStop(1, "transparent");
        ctx.fillStyle = g;
        ctx.fillRect(x - r, y - r, r * 2, r * 2);
      }
      glow(590, 190, 300, "rgba(0,208,188,.19)");
      glow(206, 421, 270, "rgba(0,119,242,.23)");
      for (let j = 0; j < 108; j++) {
        const t = j / 107;
        const color = t < 0.54 ? "52,255,223" : "65,177,255";
        ctx.lineWidth = j % 10 === 0 ? 1.25 : 0.6;
        ctx.strokeStyle =
          "rgba(" + color + "," + (0.15 + 0.18 * Math.cos(t * 9)) + ")";
        ctx.beginPath();
        for (let x = 0; x <= 800; x += 3) ctx.lineTo(x, height(x, t));
        ctx.stroke();
        for (let x = -12; x < 800; x += 5.4) {
          const px = x + t * 45;
          const y = height(px, t);
          const light = 0.55 + 0.4 * Math.cos(t * 10 + px / 150);
          ctx.fillStyle =
            "rgba(" + color + "," + light * (0.32 + rand() * 0.65) + ")";
          const size = 0.55 + light * 0.65;
          ctx.beginPath();
          ctx.arc(px, y, size, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      for (const [x, t, dy] of [
        [85, 0.28, 67],
        [233, 0.25, 143],
        [383, 0.4, 72],
        [552, 0.12, 86],
        [703, 0.49, 138],
      ]) {
        const y = height(x, t),
          top = y - dy;
        ctx.strokeStyle = "rgba(94,255,222,.65)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, y);
        ctx.lineTo(x, top);
        ctx.stroke();
        glow(x, top, 38, "rgba(18,255,212,.43)");
        for (const r of [20, 11, 5]) {
          ctx.beginPath();
          ctx.arc(x, top, r, 0, Math.PI * 2);
          ctx.fillStyle = r === 5 ? "#bafff5" : "rgba(59,255,216,.14)";
          ctx.fill();
          ctx.strokeStyle = "rgba(78,255,219,.45)";
          ctx.stroke();
        }
        ctx.fillStyle = "#bafff5";
        ctx.beginPath();
        ctx.arc(x, y, 3.4, 0, 2 * Math.PI);
        ctx.fill();
      }
    }
    const observer = new ResizeObserver(draw);
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  return <canvas aria-hidden ref={ref} />;
}
