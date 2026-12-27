import {
  createContext,
  useContext,
  useEffect,
  useLayoutEffect,
  useRef,
} from "react";
import { Application, Sprite, Texture } from "pixi.js";
import { felt, skyline, surface, random } from "./art";
import { cardUrl, card, Ink } from "./deck";

export const CardInk = createContext<Ink>("classic");
export function ImageCard({
  code,
  best = false,
}: {
  code?: string;
  best?: boolean;
}) {
  const mode = useContext(CardInk);
  return (
    <img
      draggable={false}
      className={"playing-card" + (best ? " best" : "")}
      src={cardUrl(code || "", mode)}
      alt={code?.replace("T", "10") || "暗牌"}
    />
  );
}
export function Sky() {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    ref.current!.replaceChildren(skyline());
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

// The invariant table layer is rendered once. The separate foreground
// timeline can animate, interrupt or skip without reallocating Pixi textures.
export function Scene() {
  const mount = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const root = mount.current!;
    let disposed = false;
    const app = new Application();
    const table = felt(),
      back = card("");
    const textures: Texture[] = [];
    const fallback = () => {
      const { el, c } = surface(1240, 536);
      c.drawImage(table, 0, 0, 1240, 536);
      c.translate(282, 266);
      c.rotate(-0.12);
      for (let j = 0; j < 5; j++)
        c.drawImage(back, -30 + j, -33 - j * 3, 60, 84);
      root.replaceChildren(el);
    };
    async function init() {
      try {
        await app.init({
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
        app.destroy(true);
        return;
      }
      const sprite = (
        img: HTMLCanvasElement,
        x: number,
        y: number,
        w: number,
        r = 0,
      ) => {
        const tx = Texture.from(img, true);
        tx.source.scaleMode = "nearest";
        textures.push(tx);
        const s = new Sprite(tx);
        s.anchor.set(0.5);
        s.position.set(x, y);
        s.scale.set(w / tx.width);
        s.rotation = r;
        app.stage.addChild(s);
      };
      sprite(table, 620, 268, 1240);
      const pile = surface(86, 120);
      for (let j = 0; j < 5; j++) pile.c.drawImage(back, 4 + j, 16 - j * 3);
      sprite(pile.el, 282, 266, 74, -0.12);
      app.render();
      root.replaceChildren(app.canvas);
    }
    init();
    return () => {
      disposed = true;
      if (app.renderer) app.destroy(true, { children: true });
      textures.forEach((t) => t.destroy(true));
    };
  }, []);
  return <div className="scene" ref={mount} aria-hidden="true" />;
}
