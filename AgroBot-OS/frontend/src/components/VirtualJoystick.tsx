import React, { useRef, useState } from "react";

interface VirtualJoystickProps {
  maxSpeed: number;
  disabled?: boolean;
  onChange: (left: number, right: number) => void;
  onRelease: () => void;
}

export const VirtualJoystick: React.FC<VirtualJoystickProps> = ({
  maxSpeed,
  disabled,
  onChange,
  onRelease,
}) => {
  const padRef = useRef<HTMLDivElement | null>(null);
  const [knob, setKnob] = useState({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const radius = 64;

  const updateFromPointer = (clientX: number, clientY: number) => {
    if (!padRef.current || disabled) return;
    const rect = padRef.current.getBoundingClientRect();
    const cx = rect.left + rect.width / 2;
    const cy = rect.top + rect.height / 2;
    let dx = clientX - cx;
    let dy = clientY - cy;
    const dist = Math.hypot(dx, dy);
    if (dist > radius) {
      dx = (dx / dist) * radius;
      dy = (dy / dist) * radius;
    }
    setKnob({ x: dx, y: dy });

    // Arcade-drive mixing: forward = -dy, turn = dx
    const forward = -dy / radius;
    const turn = dx / radius;
    const left = Math.round(Math.max(-1, Math.min(1, forward + turn)) * maxSpeed);
    const right = Math.round(Math.max(-1, Math.min(1, forward - turn)) * maxSpeed);
    onChange(left, right);
  };

  const release = () => {
    setDragging(false);
    setKnob({ x: 0, y: 0 });
    onRelease();
  };

  return (
    <div
      ref={padRef}
      onPointerDown={(e) => {
        if (disabled) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        setDragging(true);
        updateFromPointer(e.clientX, e.clientY);
      }}
      onPointerMove={(e) => {
        if (dragging) updateFromPointer(e.clientX, e.clientY);
      }}
      onPointerUp={release}
      onPointerCancel={release}
      className={`relative mx-auto flex h-44 w-44 touch-none select-none items-center justify-center rounded-full border-2 ${
        disabled
          ? "border-[#0d5753]/50 bg-[#012321] opacity-50"
          : "border-[#ff6a1f]/70 bg-[#012321] shadow-inner shadow-black/40"
      }`}
    >
      <div className="pointer-events-none absolute inset-4 rounded-full border border-dashed border-[#f3ebdd]/25" />
      <div className="pointer-events-none absolute h-full w-px bg-[#0d5753]/60" />
      <div className="pointer-events-none absolute h-px w-full bg-[#0d5753]/60" />
      <div
        style={{ transform: `translate(${knob.x}px, ${knob.y}px)` }}
        className="pointer-events-none h-12 w-12 rounded-full border-2 border-[#f3ebdd] bg-[#ff6a1f] shadow-lg shadow-[#ff6a1f]/30 transition-transform duration-75"
      />
    </div>
  );
};
