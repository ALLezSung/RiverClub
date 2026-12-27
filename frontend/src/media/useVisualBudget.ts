import { useEffect, useState } from "react";
import type { Effects } from "../types";

// A single missed frame (e.g. resizing the window) is not sustained load.
// Count slow intervals as well as their share of elapsed time. Restore the
// background only after several steady windows, so it cannot flicker.
export function useVisualBudget(prefs: Effects, atTable: boolean): Effects {
  const [limited, limit] = useState(false);
  const monitor = prefs.decor && atTable;

  useEffect(() => {
    if (!monitor) {
      limit(false);
      return;
    }
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    let id = 0,
      last = 0,
      windowMs = 0,
      slowMs = 0,
      slowFrames = 0,
      steady = 0;
    function sample(now: number) {
      const dt = last ? now - last : 0;
      last = now;
      windowMs += dt;
      if (dt >= 30) {
        slowMs += dt;
        slowFrames++;
      }
      if (windowMs >= 1000) {
        const ratio = slowMs / windowMs;
        steady = ratio < 0.12 ? steady + 1 : 0;
        if (slowFrames >= 5 && ratio > 0.4) limit(true);
        else if (steady === 4) limit(false);
        windowMs = slowMs = slowFrames = 0;
      }
      id = requestAnimationFrame(sample);
    }

    function reset() {
      cancelAnimationFrame(id);
      last = windowMs = slowMs = slowFrames = steady = 0;
      limit(false);
      if (!document.hidden && !motion.matches)
        id = requestAnimationFrame(sample);
    }
    reset();
    document.addEventListener("visibilitychange", reset);
    motion.addEventListener("change", reset);
    return () => {
      cancelAnimationFrame(id);
      document.removeEventListener("visibilitychange", reset);
      motion.removeEventListener("change", reset);
    };
  }, [monitor]);

  // Only the presentation context sees this override. The editor, server,
  // other windows, timeline speed, camera shake and audio keep the real prefs.
  return limited && monitor ? { ...prefs, decor: false } : prefs;
}
