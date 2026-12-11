import { useEffect, useRef } from 'react';
import './SIAnimatedAIWallpaper.css';

/**
 * SI Animated AI Wallpaper
 * Use <SIAnimatedAIWallpaper /> as a full-screen background or place it inside
 * a container with a defined height. Set `className` to customize the wrapper.
 */
export default function SIAnimatedAIWallpaper({ className = '' }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    const ctx = canvas.getContext('2d');
    if (!ctx) return undefined;

    let width = 0;
    let height = 0;
    let dpr = 1;
    let stars = [];
    let frameId = 0;
    let running = true;
    const reducedMotion = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    const resize = () => {
      dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth || window.innerWidth;
      height = canvas.clientHeight || window.innerHeight;
      canvas.width = Math.floor(width * dpr);
      canvas.height = Math.floor(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      stars = Array.from(
        { length: Math.min(190, Math.floor((width * height) / 6500)) },
        () => ({
          x: Math.random() * width,
          y: Math.random() * height,
          r: Math.random() * 1.5 + 0.25,
          a: Math.random() * 0.75 + 0.15,
          s: Math.random() * 0.45 + 0.08,
          p: Math.random() * Math.PI * 2,
          red: Math.random() > 0.62,
        }),
      );
    };

    const draw = (time) => {
      if (!running) return;
      ctx.clearRect(0, 0, width, height);
      for (const star of stars) {
        if (!reducedMotion) star.y -= star.s;
        if (star.y < 0) {
          star.y = height;
          star.x = Math.random() * width;
        }
        const twinkle = reducedMotion ? 1 : 0.55 + 0.45 * Math.sin(time * 0.0015 + star.p);
        ctx.globalAlpha = star.a * twinkle;
        ctx.fillStyle = star.red ? '#ff5555' : '#fff4ef';
        ctx.shadowBlur = star.red ? 8 : 3;
        ctx.shadowColor = star.red ? '#ff172b' : '#ffffff';
        ctx.beginPath();
        ctx.arc(star.x, star.y, star.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.globalAlpha = 1;
      ctx.shadowBlur = 0;
      if (!reducedMotion) frameId = window.requestAnimationFrame(draw);
    };

    const onResize = () => resize();
    window.addEventListener('resize', onResize);
    resize();
    if (reducedMotion) draw(0);
    else frameId = window.requestAnimationFrame(draw);

    return () => {
      running = false;
      window.cancelAnimationFrame(frameId);
      window.removeEventListener('resize', onResize);
    };
  }, []);

  return (
    <div className={`si-wallpaper ${className}`.trim()} aria-label="SI animated AI wallpaper">
      <main className="scene">
        <div className="bg" />
        <div className="bloom" />
        <div className="ring r1" />
        <div className="ring r2" />
        <div className="ring r3" />
        <div className="axis" />
        <div className="axis y" />
        <canvas ref={canvasRef} className="stars-canvas" aria-hidden="true" />
        <div className="scan" />
        <div className="vignette" />
        <div className="corner tl" />
        <div className="corner tr" />
        <div className="corner bl" />
        <div className="corner br" />
        <div className="label"><span className="dot" />SI · ARTIFICIAL INTELLIGENCE</div>
        <div className="status">CORE ONLINE<br />ENERGY SIGNATURE: STABLE</div>
      </main>
    </div>
  );
}
