import { useEffect, useState } from "react";

// This subtree is absent when effects are off. The static skyline is a
// sibling, so it survives visibility changes and performance reductions.
export function Atmosphere() {
  const [live, setLive] = useState(!document.hidden);
  useEffect(() => {
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    const sync = () => setLive(!document.hidden && !reduced.matches);
    document.addEventListener("visibilitychange", sync);
    reduced.addEventListener("change", sync);
    sync();
    return () => {
      document.removeEventListener("visibilitychange", sync);
      reduced.removeEventListener("change", sync);
    };
  }, []);
  useEffect(() => {
    if (!live) return;
    const sky = document.querySelector<HTMLCanvasElement>(".sky canvas");
    if (!sky) return;
    let id = 0,
      x = 0,
      y = 0;
    const track = (e: PointerEvent) => {
      x = (e.clientX / innerWidth - 0.5) * -10;
      y = (e.clientY / innerHeight - 0.5) * -6;
      if (!id)
        id = requestAnimationFrame(() => {
          sky.style.transform =
            "translate(" + x + "px," + y + "px) scale(1.018)";
          id = 0;
        });
    };
    window.addEventListener("pointermove", track, { passive: true });
    return () => {
      window.removeEventListener("pointermove", track);
      cancelAnimationFrame(id);
      sky.style.removeProperty("transform");
    };
  }, [live]);
  if (!live) return null;
  return (
    <div className="night-air" aria-hidden="true">
      <div className="mist" />
      <div className="mist east" />
      <div className="harbor-light" />
      {Array.from({ length: 20 }, (_, i) => (
        <i
          key={i}
          style={{
            left: 3 + ((i * 43) % 95) + "%",
            top: 10 + ((i * 31) % 88) + "%",
            animationDelay: -((i * 17) % 12) + "s",
            animationDuration: 8 + (i % 5) + "s",
          }}
        />
      ))}
    </div>
  );
}
