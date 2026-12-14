import { useEffect, useRef } from "react";

const STAGES = [
  { id: 0, label: "1. Understand", sub: "LANG · INTENT", color: "#d6dee8" },
  { id: 1, label: "2. Route", sub: "LOCAL · CLOUD", color: "#9db6cc" },
  { id: 2, label: "3. Execute", sub: "TOOLS · PC", color: "#9ec4b8" },
  { id: 3, label: "4. Verify", sub: "CHECK · SAFETY", color: "#b4aac8" },
  { id: 4, label: "5. Deliver", sub: "VOICE · OUT", color: "#c8ab9e" },
];

const BASE_NODES = [
  { id: "A1", name: "PLAN", role: "ROUTER", stage: 0, xFrac: 0.25, yFrac: 0.72, r: 22, color: "#d6dee8" },
  { id: "A2", name: "FIND", role: "VOICE", stage: 1, xFrac: 0.42, yFrac: 0.40, r: 25, color: "#9db6cc" },
  { id: "A3", name: "FIND", role: "MEMORY", stage: 1, xFrac: 0.45, yFrac: 0.50, r: 24, color: "#9db6cc" },
  { id: "A4", name: "CODE", role: "EXEC", stage: 2, xFrac: 0.56, yFrac: 0.59, r: 21, color: "#9ec4b8" },
  { id: "A5", name: "CODE", role: "LAPTOP", stage: 2, xFrac: 0.59, yFrac: 0.46, r: 24, color: "#9ec4b8" },
  { id: "A6", name: "CODE", role: "FILES", stage: 2, xFrac: 0.60, yFrac: 0.34, r: 26, color: "#9ec4b8" },
  { id: "A7", name: "CRIT", role: "VERIFY", stage: 3, xFrac: 0.75, yFrac: 0.45, r: 25, color: "#b4aac8" },
  { id: "A8", name: "SHIP", role: "OUTPUT", stage: 4, xFrac: 0.90, yFrac: 0.48, r: 28, color: "#c8ab9e" },
];

const LINKS = [
  [0, 1],
  [0, 2],
  [1, 5],
  [2, 3],
  [2, 4],
  [3, 6],
  [4, 6],
  [5, 6],
  [6, 7],
];

// Generate Fibonacci sphere points once
function makeSpherePoints(count = 72) {
  const pts = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < count; i++) {
    const y = 1 - (i / (count - 1)) * 2;
    const radius = Math.sqrt(1 - y * y);
    const theta = golden * i;
    pts.push([Math.cos(theta) * radius, y, Math.sin(theta) * radius]);
  }
  return pts;
}

const SPHERE_PTS = makeSpherePoints(76);

export default function AgentMeshCanvas({
  orbState = "idle",
  activeTools = [],
  audioLevel = 0,
  onSelectNode,
}) {
  const canvasRef = useRef(null);
  const stateRef = useRef({ orbState, activeTools, audioLevel, mouseX: -999, mouseY: -999 });

  useEffect(() => {
    stateRef.current.orbState = orbState;
    stateRef.current.activeTools = activeTools;
    stateRef.current.audioLevel = audioLevel;
  }, [orbState, activeTools, audioLevel]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext("2d");
    if (!ctx) return undefined;

    let w = 0;
    let h = 0;
    let dpr = 1;
    let raf = 0;
    const pulses = Array.from({ length: 6 }, (_, i) => ({
      linkIdx: i % LINKS.length,
      t: Math.random(),
      speed: 0.004 + Math.random() * 0.004,
    }));

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const onMouseMove = (e) => {
      stateRef.current.mouseX = e.clientX;
      stateRef.current.mouseY = e.clientY;
    };

    const onClick = (e) => {
      if (!onSelectNode) return;
      for (const n of BASE_NODES) {
        const nx = n.xFrac * w;
        const ny = n.yFrac * h;
        if (Math.hypot(e.clientX - nx, e.clientY - ny) <= n.r + 14) {
          onSelectNode(n);
          break;
        }
      }
    };

    window.addEventListener("resize", resize);
    window.addEventListener("mousemove", onMouseMove);
    canvas.addEventListener("click", onClick);
    resize();

    const draw = (time) => {
      const { orbState: curState, audioLevel: lvl, mouseX, mouseY } = stateRef.current;
      const busy = curState === "thinking" || curState === "speaking" || curState === "listening";
      const speedMult = curState === "thinking" ? 2.4 : busy ? 1.5 : 0.7;

      ctx.clearRect(0, 0, w, h);

      // 1. Subtle volumetric mist streaks + central radial glow matching reference
      const rad = ctx.createRadialGradient(w * 0.56, h * 0.46, 20, w * 0.56, h * 0.46, Math.max(w, h) * 0.48);
      rad.addColorStop(0, busy ? "rgba(74, 102, 138, 0.28)" : "rgba(52, 68, 92, 0.22)");
      rad.addColorStop(0.5, "rgba(24, 30, 40, 0.12)");
      rad.addColorStop(1, "rgba(10, 11, 13, 0)");
      ctx.fillStyle = rad;
      ctx.fillRect(0, 0, w, h);

      // Horizontal misty light bands
      ctx.save();
      for (let i = 0; i < 5; i++) {
        const by = h * (0.24 + i * 0.14) + Math.sin(time * 0.0003 + i) * 14;
        const band = ctx.createLinearGradient(w * 0.18, by, w * 0.96, by);
        band.addColorStop(0, "rgba(255,255,255,0)");
        band.addColorStop(0.5, "rgba(140, 165, 198, 0.035)");
        band.addColorStop(1, "rgba(255,255,255,0)");
        ctx.fillStyle = band;
        ctx.fillRect(0, by - 26, w, 52);
      }
      ctx.restore();

      // 2. Five faint vertical stage guide lines
      ctx.strokeStyle = "rgba(214, 222, 232, 0.06)";
      ctx.lineWidth = 1;
      for (const st of STAGES) {
        const sx = (0.25 + st.id * 0.162) * w;
        ctx.beginPath();
        ctx.moveTo(sx, 54);
        ctx.lineTo(sx, h - 52);
        ctx.stroke();
      }

      // 3. Links & traveling transit pulses
      ctx.lineWidth = 1;
      for (const [aIdx, bIdx] of LINKS) {
        const a = BASE_NODES[aIdx];
        const b = BASE_NODES[bIdx];
        const ax = a.xFrac * w;
        const ay = a.yFrac * h;
        const bx = b.xFrac * w;
        const by = b.yFrac * h;
        ctx.strokeStyle = busy ? "rgba(190, 208, 228, 0.22)" : "rgba(170, 185, 204, 0.12)";
        ctx.beginPath();
        ctx.moveTo(ax, ay);
        ctx.lineTo(bx, by);
        ctx.stroke();
      }

      for (const p of pulses) {
        p.t += p.speed * speedMult;
        if (p.t >= 1) {
          p.t = 0;
          p.linkIdx = (p.linkIdx + 1) % LINKS.length;
        }
        const [aIdx, bIdx] = LINKS[p.linkIdx];
        const a = BASE_NODES[aIdx];
        const b = BASE_NODES[bIdx];
        const px = (a.xFrac + (b.xFrac - a.xFrac) * p.t) * w;
        const py = (a.yFrac + (b.yFrac - a.yFrac) * p.t) * h;
        ctx.fillStyle = busy ? "rgba(235, 242, 250, 0.85)" : "rgba(214, 222, 232, 0.55)";
        ctx.beginPath();
        ctx.arc(px, py, busy ? 2.2 : 1.6, 0, Math.PI * 2);
        ctx.fill();
      }

      // 4. 3D Dotted Fibonacci Spheres for each Agent Node
      for (let idx = 0; idx < BASE_NODES.length; idx++) {
        const node = BASE_NODES[idx];
        const cx = node.xFrac * w;
        const cy = node.yFrac * h + Math.sin(time * 0.0008 + idx) * 4;
        const dist = Math.hypot(mouseX - cx, mouseY - cy);
        const hovered = dist < node.r + 22;
        const scale = (hovered ? 1.14 : 1) + (busy ? lvl * 0.12 : 0);
        const radius = node.r * scale;

        const rotY = time * 0.00055 * speedMult + idx * 0.9;
        const rotX = 0.35 + Math.sin(time * 0.0003 + idx) * 0.18;
        const cosY = Math.cos(rotY);
        const sinY = Math.sin(rotY);
        const cosX = Math.cos(rotX);
        const sinX = Math.sin(rotX);

        // Subtle tilted orbit axis
        ctx.strokeStyle = hovered ? "rgba(223, 227, 232, 0.24)" : "rgba(214, 222, 232, 0.09)";
        ctx.beginPath();
        ctx.moveTo(cx - radius * 1.45, cy + radius * 0.75);
        ctx.lineTo(cx + radius * 1.45, cy - radius * 0.75);
        ctx.stroke();

        if (hovered || (curState === "thinking" && idx >= 3 && idx <= 5)) {
          ctx.strokeStyle = "rgba(214, 222, 232, 0.16)";
          ctx.beginPath();
          ctx.arc(cx, cy, radius * 1.45, 0, Math.PI * 2);
          ctx.stroke();
        }

        for (const [px0, py0, pz0] of SPHERE_PTS) {
          const x1 = px0 * cosY - pz0 * sinY;
          const z1 = px0 * sinY + pz0 * cosY;
          const y2 = py0 * cosX - z1 * sinX;
          const z2 = py0 * sinX + z1 * cosX;

          const depthAlpha = 0.22 + ((z2 + 1) * 0.5) * 0.72;
          ctx.globalAlpha = hovered ? Math.min(1, depthAlpha + 0.2) : depthAlpha;
          ctx.fillStyle = node.color;
          ctx.beginPath();
          ctx.arc(cx + x1 * radius, cy + y2 * radius, z2 > 0 ? 1.35 : 0.95, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.globalAlpha = 1;

        // Crisp monospace node tag matching "A2 FIND WRIT"
        ctx.font = "500 10.5px 'JetBrains Mono', ui-monospace, monospace";
        ctx.fillStyle = hovered ? "#ffffff" : "rgba(223, 227, 232, 0.78)";
        ctx.fillText(`${node.id} ${node.name} ${node.role}`, cx + radius + 9, cy - 2);
      }

      raf = requestAnimationFrame(draw);
    };

    raf = requestAnimationFrame(draw);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", resize);
      window.removeEventListener("mousemove", onMouseMove);
      canvas.removeEventListener("click", onClick);
    };
  }, [onSelectNode]);

  return <canvas ref={canvasRef} className="mesh-canvas" aria-hidden="true" />;
}
