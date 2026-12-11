import { useEffect, useRef, useState } from "react";
import "./SIOrb.css";

/**
 * SI interactive AI orb.
 *
 * Props:
 *   state: "idle" | "listening" | "thinking" | "speaking"
 *   audioLevel: number from 0 to 1 (optional, for speaking animation)
 *   showLabel: boolean
 *   className: optional wrapper class
 *   onActivate: optional callback when the orb is clicked
 */
export default function SIOrb({
  state = "idle",
  audioLevel = 0,
  showLabel = true,
  className = "",
  onActivate,
}) {
  const orbRef = useRef(null);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReducedMotion(media.matches);
    update();
    media.addEventListener?.("change", update);
    return () => media.removeEventListener?.("change", update);
  }, []);

  const safeLevel = Math.max(0, Math.min(1, Number(audioLevel) || 0));
  const style = { "--audio-level": safeLevel };

  return (
    <section
      className={`si-orb-scene ${className} ${reducedMotion ? "si-reduced-motion" : ""}`}
      data-state={state}
      style={style}
      aria-label={`SI AI assistant: ${state}`}
    >
      <button
        ref={orbRef}
        type="button"
        className="si-orb-button"
        onClick={onActivate}
        aria-label={state === "listening" ? "SI is listening" : "Activate SI assistant"}
      >
        <span className="si-orb-aura" aria-hidden="true" />
        <span className="si-orb-halo si-orb-halo-one" aria-hidden="true" />
        <span className="si-orb-halo si-orb-halo-two" aria-hidden="true" />
        <span className="si-orb-ring si-orb-ring-one" aria-hidden="true" />
        <span className="si-orb-ring si-orb-ring-two" aria-hidden="true" />
        <span className="si-orb-ring si-orb-ring-three" aria-hidden="true" />
        <span className="si-orb-smoke si-orb-smoke-one" aria-hidden="true" />
        <span className="si-orb-smoke si-orb-smoke-two" aria-hidden="true" />
        <span className="si-orb-smoke si-orb-smoke-three" aria-hidden="true" />
        <span className="si-orb-core" aria-hidden="true">
          <span className="si-orb-core-glint" />
        </span>
        <span className="si-orb-scan" aria-hidden="true" />
        <span className="si-orb-speck si-speck-one" aria-hidden="true" />
        <span className="si-orb-speck si-speck-two" aria-hidden="true" />
        <span className="si-orb-speck si-speck-three" aria-hidden="true" />
        <span className="si-orb-speck si-speck-four" aria-hidden="true" />
      </button>
      {showLabel && (
        <div className="si-orb-caption" aria-live="polite">
          <span className="si-orb-name">SI</span>
          <span className="si-orb-divider">·</span>
          <span className="si-orb-status">
            {state === "idle" && "READY"}
            {state === "listening" && "LISTENING"}
            {state === "thinking" && "PROCESSING"}
            {state === "speaking" && "SPEAKING"}
          </span>
        </div>
      )}
    </section>
  );
}
