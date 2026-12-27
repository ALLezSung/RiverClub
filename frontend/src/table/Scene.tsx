import { useEffect, useRef } from "react";
import { Application, Sprite, Texture } from "pixi.js";
import { card, chip, felt, skyline, surface, random } from "./art";
import { Game } from "../types";

const cache = new Map<string, HTMLCanvasElement>();
export function art(id: string) {
  if (!cache.has(id))
    cache.set(
      id,
      id === "sky"
        ? skyline()
        : id === "felt"
          ? felt()
          : id.startsWith("#")
            ? chip(id)
            : card(id),
    );
  return cache.get(id)!;
}
export function ImageCard({ code }: { code: string }) {
  return (
    <img
      className="playing-card"
      src={art(code || "").toDataURL()}
      alt={code || "暗牌"}
    />
  );
}
export function Sky() {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    ref.current!.appendChild(art("sky"));
  }, []);
  return <div className="sky" ref={ref} aria-hidden="true" />;
}
export function avatar(index: number) {
  const r = random(405 + index);
  const { el, rect } = surface(24, 24);
  const color = [
    "#ffca60",
    "#a399fc",
    "#66e5c8",
    "#fd8377",
    "#95caff",
    "#e5a0ed",
    "#ffbb84",
    "#99cd80",
  ][index];
  const skin = ["#e5a270", "#ffcd92", "#bc794f", "#ffdcab"][index % 4];
  const ink = "#21152e",
    hair = [
      "#543347",
      "#673660",
      "#35253b",
      "#a44a3e",
      "#524563",
      "#793657",
      "#623431",
      "#513442",
    ][index];
  rect(0, 0, 24, 24, color);
  rect(0, 16, 24, 8, "#1f123844");
  rect(3, 20, 18, 4, ink);
  rect(6, 18, 12, 6, ink);
  rect(9, 18, 6, 3, skin);
  rect(5, 6, 14, 12, ink);
  rect(7, 16, 10, 4, ink);
  rect(6, 7, 12, 10, skin);
  rect(8, 17, 8, 2, skin);
  rect(5, 12, 14, 3, skin);
  rect(6, 15, 2, 2, "#c47662");
  rect(5, 4, 14, 5, ink);
  rect(7, 2, 10, 4, ink);
  rect(6, 5, 12, 3, hair);
  for (let i = 0; i < 6; i++)
    rect(6 + i * 2, 3 + Math.floor(r() * 3), 2, Math.floor(r() * 5) + 3, hair);
  rect(4, 7, 3, 6, hair);
  rect(17, 6, 2, 5, hair);
  rect(9, 11, 2, 3, ink);
  rect(15, 11, 2, 3, ink);
  rect(11, 16, 4, 1, "#793a3a");
  if (index % 3 === 0) {
    rect(7, 11, 11, 2, ink);
    rect(8, 12, 4, 2, ink);
    rect(14, 12, 4, 2, ink);
    rect(8, 11, 2, 1, "#a9dbfd");
    rect(14, 11, 2, 1, "#a9dbfd");
  }
  if (index % 3 === 1) {
    rect(5, 3, 14, 4, ink);
    rect(3, 6, 18, 2, ink);
    rect(6, 5, 12, 1, color);
  }
  if (index % 3 === 2) {
    rect(5, 6, 14, 2, "#f0475c");
    rect(3, 7, 3, 3, "#f0475c");
  }
  return el.toDataURL();
}

type Piece = {
  id: string;
  tex: string;
  x: number;
  y: number;
  width: number;
  angle: number;
};
function parts(g: Game): Piece[] {
  const pieces: Piece[] = [
    { id: "table", tex: "felt", x: 620, y: 268, width: 1240, angle: 0 },
  ];
  function place(
    id: string,
    tex: string,
    x: number,
    y: number,
    width: number,
    angle = 0,
  ) {
    pieces.push({ id, tex, x, y, width, angle });
  }
  for (let i = 0; i < 5; i++)
    if (g.board[i])
      place("board" + g.hand + "_" + i, g.board[i], 430 + 95 * i, 263, 85);
  for (let i = 0; i < 3; i++)
    place("deck" + i, "", 246 + i * 1.8, 265 - i * 3, 62, -8);
  ["#ee5263", "#7065dd", "#ffae3e"].forEach((col, j) => {
    const count = Math.min(
      8,
      1 + Math.floor(Math.log2(g.pot / g.big + 1)) + (j % 2) * 2,
    );
    for (let i = 0; i < count; i++)
      place(
        "pot" + j + "_" + i,
        col,
        925 + j * 34,
        292 - 5 * i + (j % 2 ? 10 : 0),
        39,
      );
  });
  return pieces;
}
// Pixi owns the table textures and transforms. A Canvas path keeps software-only PCs playable.
export function Scene({ g }: { g: Game }) {
  const mount = useRef<HTMLDivElement>(null);
  const latest = useRef(g);
  latest.current = g;
  const update = useRef<() => void>(() => {});
  useEffect(() => {
    let disposed = false,
      app: Application | undefined;
    const el = mount.current!;
    let frame = 0;
    const views = new Map<string, Sprite>();
    const textures = new Map<string, Texture>();
    function fallback() {
      const { el: canvas, c } = surface(1240, 536);
      el.replaceChildren(canvas);
      update.current = () => {
        c.clearRect(0, 0, 1240, 536);
        for (const p of parts(latest.current)) {
          const source = art(p.tex),
            h = (p.width * source.height) / source.width;
          c.save();
          c.translate(p.x, p.y);
          c.rotate((Math.PI * p.angle) / 180);
          c.drawImage(source, -p.width / 2, -h / 2, p.width, h);
          c.restore();
        }
      };
      update.current();
    }
    async function init() {
      const a = new Application();
      try {
        await a.init({
          width: 1240,
          height: 536,
          backgroundAlpha: 0,
          antialias: false,
          autoStart: false,
          preference: "webgl",
        });
      } catch {
        if (!disposed) fallback();
        return;
      }
      if (disposed) {
        a.destroy(true);
        return;
      }
      app = a;
      el.replaceChildren(a.canvas);
      update.current = () => {
        cancelAnimationFrame(frame);
        const next = parts(latest.current);
        for (const [id, v] of views)
          if (!next.some((p) => p.id === id)) {
            v.destroy();
            views.delete(id);
          }
        const tween = next.map((p) => {
          let s = views.get(p.id);
          if (!textures.has(p.tex)) {
            const tx = Texture.from(art(p.tex), true);
            tx.source.scaleMode = "nearest";
            textures.set(p.tex, tx);
          }
          if (!s) {
            s = new Sprite(textures.get(p.tex)!);
            s.anchor.set(0.5);
            s.position.set(
              p.id.startsWith("board") ? 250 : p.x,
              p.id.startsWith("pot") ? 370 : p.y,
            );
            views.set(p.id, s);
            a.stage.addChild(s);
          }
          s.texture = textures.get(p.tex)!;
          s.scale.set(p.width / s.texture.width);
          return { p, s, x: s.x, y: s.y };
        });
        const start = performance.now();
        function animate(now: number) {
          const t = Math.max(0, Math.min(1, (now - start) / 330)),
            f = 1 - (1 - t) ** 3;
          for (const { s, p, x, y } of tween) {
            s.x = x + (p.x - x) * f;
            s.y = y + (p.y - y) * f;
            s.angle = p.angle - (x !== p.x ? 12 * (1 - f) : 0);
          }
          a.render();
          if (t < 1) frame = requestAnimationFrame(animate);
        }
        animate(start);
      };
      update.current();
    }
    init();
    return () => {
      disposed = true;
      cancelAnimationFrame(frame);
      app?.destroy(true, { children: true });
      textures.forEach((t) => t.destroy(true));
    };
  }, []);
  useEffect(() => {
    update.current();
  }, [g]);
  return (
    <div
      className="scene"
      ref={mount}
      aria-label={"公共牌 " + g.board.join(" ")}
    />
  );
}
