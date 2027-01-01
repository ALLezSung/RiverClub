import type { Effects } from "../types";

type Channel = "core" | "decor" | "shake" | "sound";
type Segment = {
  start: number;
  duration: number;
  draw: (p: number) => void;
  clean: () => void;
  channel: Channel;
};
const noop = () => {};

// One logical millisecond clock drives all cues. No timers or commands may
// outlive a batch. Removing a channel also removes its future segments.
export class Clock {
  private elapsed = 0;
  private previous = 0;
  private frame = 0;
  private parts: Segment[] = [];
  private animations = new Set<Animation>();
  private done = noop;
  private disposers: (() => void)[] = [];
  private readonly motion = matchMedia("(prefers-reduced-motion: reduce)");
  private prefs?: Effects;
  private speed = 1;
  private active = false;

  span(
    start: number,
    duration: number,
    draw: Segment["draw"],
    clean = noop,
    channel: Channel = "core",
  ) {
    this.parts.push({ start, duration, draw, clean, channel });
  }
  sound(time: number, fn: () => void) {
    this.span(time, 0, fn, noop, "sound");
  }
  // Let the browser interpolate transforms between display refreshes.
  // All effects use the batch origin, including those still in their delay.
  animate(
    el: HTMLElement,
    start: number,
    duration: number,
    keyframes: Keyframe[],
    dispose = noop,
  ) {
    const animation = new Animation(
      new KeyframeEffect(el, keyframes, {
        delay: start,
        duration,
        fill: "forwards",
      }),
      document.timeline,
    );
    this.animations.add(animation);
    this.span(start, duration, noop, () => {
      animation.cancel();
      this.animations.delete(animation);
      dispose();
    });
  }
  onStop(dispose: () => void) {
    this.disposers.push(dispose);
  }
  mask(el: HTMLElement | null, until: number) {
    if (!el) return;
    el.style.visibility = "hidden";
    this.span(0, until, noop, () => el.style.removeProperty("visibility"));
  }
  configure(p: Effects) {
    this.prefs = p;
    const reduced = this.motion.matches;
    const speed = p.speed * (reduced ? 3 : 1);
    if (!this.active || this.speed !== speed) {
      this.speed = speed;
      for (const animation of this.animations) {
        animation.playbackRate = speed;
        animation.startTime = this.previous - this.elapsed / speed;
      }
    }
    this.parts = this.parts.filter((part) => {
      if (
        part.channel === "core" ||
        part.channel === "sound" ||
        (!reduced && p[part.channel])
      )
        return true;
      part.clean();
      return false;
    });
  }
  play(p: Effects, done: () => void) {
    this.done = done;
    const refreshMotion = () => this.configure(this.prefs ?? p);
    this.motion.addEventListener("change", refreshMotion);
    this.onStop(() => this.motion.removeEventListener("change", refreshMotion));
    this.previous = performance.now();
    this.configure(p);
    this.active = true;
    this.tick(this.previous);
  }
  private tick = (stamp: number) => {
    if (!this.active) return;
    this.elapsed += Math.max(0, stamp - this.previous) * this.speed;
    this.previous = Math.max(this.previous, stamp);
    this.parts = this.parts.filter((part) => {
      if (this.elapsed < part.start) return true;
      const p = part.duration
        ? Math.min(1, (this.elapsed - part.start) / part.duration)
        : 1;
      // Do not replay a cascade of sounds after losing the foreground.
      if (part.channel !== "sound" || this.elapsed - part.start < 160)
        part.draw(p);
      if (p < 1) return true;
      part.clean();
      return false;
    });
    if (this.parts.length) this.frame = requestAnimationFrame(this.tick);
    else this.stop();
  };
  stop(notify = true) {
    if (!this.active) return;
    this.active = false;
    cancelAnimationFrame(this.frame);
    for (const part of this.parts) part.clean();
    this.parts = [];
    for (const release of this.disposers) release();
    this.disposers = [];
    if (notify) this.done();
    this.done = noop;
  }
}
