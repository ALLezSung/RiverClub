import type { Effects } from "../types";

type Scene = "neon" | "velvet" | "podium";
type Asset = Scene | "foley";
type Bus = "game" | "music" | "ui" | "master";
type Clip =
  | "shuffle"
  | "slide"
  | "flip"
  | "chip"
  | "sweep"
  | "thud"
  | "click"
  | "ping"
  | "spark";
type Shots = Record<Clip, [number, number]>;
type Loop = { source: AudioBufferSourceNode; gain: GainNode };
type Scoring = { scene: Scene; duel: boolean; suspense: boolean };

// Keep the shot bank and at most two recently requested music tracks.
// A muted or obscured window loses transient cues, never defers them.
class Mixer {
  private ctx?: AudioContext;
  private prefs?: Effects;
  private buses?: Record<Bus, GainNode>;
  private musicFilter?: BiquadFilterNode;
  private delayGain?: GainNode;
  private buffers = new Map<Asset, AudioBuffer>();
  private loading = new Set<Asset>();
  private recent: Scene[] = [];
  private paused = false;
  private clips?: Shots;
  private playing?: Loop;
  private current?: Scene;
  private score: Scoring = { scene: "neon", duel: false, suspense: false };
  private shots = new Set<AudioBufferSourceNode>();
  private prior = new Map<string, number>();
  private variant = 0;

  // Two visible windows share one game. Only the focused one is audible.
  private foreground() {
    return !document.hidden && document.hasFocus();
  }

  private audible(key?: Asset) {
    const p = this.prefs;
    if (!p?.master || p.muted || !this.foreground()) return false;
    return !!(key === "foley"
      ? p.game || p.ui
      : key
        ? p.music
        : p.game || p.ui || p.music);
  }

  unlock() {
    if (!this.ctx) {
      try {
        const ctx = (this.ctx = new AudioContext());
        const master = ctx.createGain(),
          game = ctx.createGain(),
          music = ctx.createGain(),
          ui = ctx.createGain();
        this.buses = { master, game, music, ui };
        const limit = ctx.createDynamicsCompressor();
        limit.threshold.value = -8;
        limit.ratio.value = 5;
        limit.attack.value = 0.004;
        limit.release.value = 0.18;
        game.connect(master);
        ui.connect(master);
        master.connect(limit).connect(ctx.destination);
        const low = (this.musicFilter = ctx.createBiquadFilter());
        low.type = "lowpass";
        low.Q.value = 0.2;
        music.connect(low).connect(master);
        // A short syncopated echo of the live 84 BPM track for the final duel.
        const delay = ctx.createDelay(1),
          send = (this.delayGain = ctx.createGain());
        delay.delayTime.value = (60 / 84) * 0.75;
        send.gain.value = 0;
        low.connect(delay).connect(send).connect(master);
        this.sync();
      } catch {
        return;
      }
    }
    if (this.ctx.state === "suspended" && this.audible())
      void this.ctx.resume().catch(() => {});
  }

  prepare(scene: Scene) {
    if (!this.ctx || !this.audible(scene)) return;
    if (this.recent[0] !== scene) {
      this.recent = [scene, ...this.recent.filter((s) => s !== scene)];
      if (this.recent.length > 2) this.buffers.delete(this.recent.pop()!);
    }
    void this.load(scene);
  }

  private async load(key: Asset) {
    if (this.buffers.has(key) || this.loading.has(key)) return;
    this.loading.add(key);
    try {
      const [res, clips] = await Promise.all([
        fetch("/audio/" + key + ".wav"),
        key === "foley" ? fetch("/audio/clips.json") : undefined,
      ]);
      if (!res.ok || (clips && !clips.ok)) return;
      const [bytes, index] = await Promise.all([
        res.arrayBuffer(),
        clips?.json(),
      ]);
      if (!this.audible(key) || (key !== "foley" && !this.recent.includes(key)))
        return;
      const buf = await this.ctx!.decodeAudioData(bytes);
      // A late decode must not bring back an evicted or superseded scene.
      if (key === "foley") this.clips = index;
      else if (!this.recent.includes(key)) return;
      this.buffers.set(key, buf);
      if (key === this.score.scene) this.sync();
    } catch {
      /* The table remains playable when audio decoding is unavailable. */
    } finally {
      this.loading.delete(key);
    }
  }
  effect(prefs: Effects) {
    this.prefs = prefs;
    if (prefs.muted || !prefs.master) this.stopShots();
    this.sync();
  }
  visit(score: Scoring) {
    if (score.scene !== this.score.scene) this.stopShots();
    this.score = score;
    this.sync();
  }
  visibility() {
    if (!this.foreground()) {
      this.stopShots();
      // Suspending the context preserves the current bar without a replay.
      this.pause();
    } else {
      this.sync();
    }
  }
  private pause() {
    if (!this.ctx || this.paused) return;
    this.paused = true;
    void this.ctx.suspend().catch(() => {});
  }
  private stopMusic() {
    const old = this.playing,
      c = this.ctx;
    if (old && c) {
      const end = c.currentTime + 0.7;
      old.gain.gain.cancelScheduledValues(c.currentTime);
      old.gain.gain.setValueAtTime(old.gain.gain.value, c.currentTime);
      old.gain.gain.linearRampToValueAtTime(0, end);
      old.source.stop(end + 0.03);
    }
    this.playing = undefined;
    this.current = undefined;
  }
  private sync() {
    const c = this.ctx,
      p = this.prefs,
      b = this.buses;
    if (!c || !p || !b) return;
    for (const key of ["master", "game", "ui", "music"] as const) {
      const level =
        key === "master" && (p.muted || !this.foreground()) ? 0 : p[key] / 100;
      b[key].gain.setTargetAtTime(
        level * (key === "music" ? 0.85 : 1),
        c.currentTime,
        0.025,
      );
    }
    const { scene, duel, suspense } = this.score;
    this.musicFilter!.frequency.setTargetAtTime(
      suspense ? 630 : duel ? 9800 : 16000,
      c.currentTime,
      0.18,
    );
    this.delayGain!.gain.setTargetAtTime(
      suspense ? 0.07 : duel ? 0.23 : 0,
      c.currentTime,
      0.25,
    );
    if (!this.audible()) {
      this.pause();
      return;
    }
    // A rapid focus/mute change can precede completion of suspend().
    if (this.paused || c.state === "suspended") void c.resume().catch(() => {});
    this.paused = false;
    if (p.game || p.ui) void this.load("foley");
    if (!p.music) {
      if (this.playing) this.stopMusic();
      return;
    }
    if (scene === this.current) return;
    if (this.playing) this.stopMusic();
    this.prepare(scene);
    const buf = this.buffers.get(scene);
    if (!buf) return;
    const source = c.createBufferSource(),
      gain = c.createGain();
    source.buffer = buf;
    source.loop = true;
    gain.gain.setValueAtTime(0, c.currentTime);
    gain.gain.linearRampToValueAtTime(1, c.currentTime + 0.8);
    source.connect(gain).connect(b.music);
    source.onended = () => {
      source.disconnect();
      gain.disconnect();
    };
    this.playing = { source, gain };
    this.current = scene;
    source.start();
  }
  stopShots() {
    for (const src of this.shots) {
      src.stop();
      src.disconnect();
    }
    this.shots.clear();
  }
  hit(name: Clip, volume = 0.65, rate = 1, bus: "game" | "ui" = "game") {
    const c = this.ctx,
      bank = this.buffers.get("foley"),
      clip = this.clips?.[name],
      p = this.prefs;
    if (
      !c ||
      c.state !== "running" ||
      !p ||
      p.muted ||
      !p.master ||
      !p[bus] ||
      !this.foreground() ||
      !bank ||
      !clip ||
      this.shots.size >= 9
    )
      return;
    const minGap = name === "slide" ? 0.023 : bus === "ui" ? 0.045 : 0.035;
    // A UI click must not mask the first table knock on a fast check.
    const key = bus + "/" + name;
    if (c.currentTime - (this.prior.get(key) ?? -1) < minGap) return;
    this.prior.set(key, c.currentTime);
    const src = c.createBufferSource(),
      gate = c.createGain();
    src.buffer = bank;
    const variant = [1, 0.982, 1.024, 0.997][this.variant++ % 4];
    src.playbackRate.value = rate * variant;
    gate.gain.value = volume;
    src.connect(gate).connect(this.buses![bus]);
    this.shots.add(src);
    src.onended = () => {
      src.disconnect();
      gate.disconnect();
      this.shots.delete(src);
    };
    src.start(0, clip[0], clip[1]);
  }
  ui(kind: "click" | "confirm" | "slide" | "hover") {
    if (kind === "slide") this.hit("chip", 0.16, 1.66, "ui");
    if (kind === "hover") this.hit("click", 0.1, 1.7, "ui");
    if (kind === "click") this.hit("click", 0.43, 1.04, "ui");
    if (kind === "confirm") this.hit("ping", 0.34, 1.13, "ui");
  }
}
export const mixer = new Mixer();
