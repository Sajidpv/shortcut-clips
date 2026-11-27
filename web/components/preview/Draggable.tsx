"use client";
import { createContext, useContext, useRef } from "react";

export const FrameContext = createContext<React.RefObject<HTMLDivElement | null> | null>(null);

interface Props {
  x: number; y: number; onMove: (x: number, y: number) => void; lockX?: boolean; lockY?: boolean;
  testId?: string; label?: string; children: React.ReactNode; style?: React.CSSProperties; width?: string;
}

/** Positions a layer by its centre (normalised 0..1) and lets the user drag it with pointer events. */
export function Draggable({ x, y, onMove, lockX, lockY, testId, label, children, style, width }: Props) {
  const frame = useContext(FrameContext);
  const drag = useRef<{ dx: number; dy: number } | null>(null);

  const norm = (e: React.PointerEvent) => {
    const r = frame?.current?.getBoundingClientRect();
    if (!r) return null;
    return { nx: (e.clientX - r.left) / r.width, ny: (e.clientY - r.top) / r.height };
  };
  return (
    <div
      data-testid={testId} aria-label={label} role="button" tabIndex={0}
      onPointerDown={(e) => {
        const n = norm(e); if (!n) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = { dx: x - n.nx, dy: y - n.ny };
        e.stopPropagation();
      }}
      onPointerMove={(e) => {
        if (!drag.current) return;
        const n = norm(e); if (!n) return;
        const nx = Math.min(1, Math.max(0, n.nx + drag.current.dx));
        const ny = Math.min(1, Math.max(0, n.ny + drag.current.dy));
        onMove(lockX ? x : +nx.toFixed(4), lockY ? y : +ny.toFixed(4));
      }}
      onPointerUp={(e) => { drag.current = null; e.currentTarget.releasePointerCapture?.(e.pointerId); }}
      onPointerCancel={() => { drag.current = null; }}
      onKeyDown={(e) => {
        const step = e.shiftKey ? 0.02 : 0.005;
        if (e.key === "ArrowLeft" && !lockX) onMove(Math.max(0, x - step), y);
        if (e.key === "ArrowRight" && !lockX) onMove(Math.min(1, x + step), y);
        if (e.key === "ArrowUp" && !lockY) onMove(x, Math.max(0, y - step));
        if (e.key === "ArrowDown" && !lockY) onMove(x, Math.min(1, y + step));
      }}
      className="group/drag absolute cursor-grab touch-none select-none active:cursor-grabbing"
      style={{ left: `${x * 100}%`, top: `${y * 100}%`, transform: "translate(-50%,-50%)", width, ...style }}
    >
      {children}
      <span className="pointer-events-none absolute -inset-1 rounded border border-dashed border-accent opacity-0 group-hover/drag:opacity-80 group-focus-visible/drag:opacity-100" />
    </div>
  );
}
