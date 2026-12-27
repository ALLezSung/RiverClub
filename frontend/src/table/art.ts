// All art is drawn on low-resolution integer grids. No remote textures.
export function surface(w: number, h: number) {
  const el = document.createElement("canvas");
  el.width = w;
  el.height = h;
  const c = el.getContext("2d")!;
  c.imageSmoothingEnabled = false;
  function rect(x: number, y: number, w: number, h: number, color: string) {
    c.fillStyle = color;
    c.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
  }
  function line(
    x: number,
    y: number,
    X: number,
    Y: number,
    col: string,
    size = 1,
  ) {
    const d = Math.max(1, Math.abs(X - x), Math.abs(Y - y));
    for (let i = 0; i <= d; i++)
      rect(x + ((X - x) * i) / d, y + ((Y - y) * i) / d, size, size, col);
  }
  function grad(y: number, h: number, colors: string[]) {
    const g = c.createLinearGradient(0, y, 0, y + h);
    colors.forEach((x, i) => g.addColorStop(i / (colors.length - 1), x));
    c.fillStyle = g;
    c.fillRect(0, y, w, h);
  }
  return { el, c, rect, line, grad };
}
export function random(seed: number) {
  return () =>
    (seed = (Math.imul(1664525, seed) + 1013904223) >>> 0) / 4294967296;
}
// One shared sprite for every eliminated seat, including the hero.
export function knockoutAvatar() {
  const rows = [
    ".......llllll.......",
    ".....llwwwwwwll.....",
    "....lwwwwwwwwwwl....",
    "...lwwwwwwwwwwwws...",
    "...lwwwwwwwwwwwws...",
    "..lwwwwwwwwwwwwwws..",
    "..lww...wwww...wws..",
    "..lwp...pwwp...pws..",
    "..lwp...pwwp...pws..",
    "..lwwpppwwwwpppwws..",
    "..swwwwww..wwwwwws..",
    "...sswwwp..pwwwss...",
    ".....swwwwwwwws.....",
    "......swwwwwws......",
    "......sw.ww.ws......",
    "......sp.pp.ps......",
  ];
  const palette: Record<string, string> = {
    l: "#fff1ce",
    w: "#ffc0ac",
    s: "#d05275",
    p: "#f17984",
  };
  const { el, rect } = surface(20, 20);
  rect(0, 0, 20, 20, "#2c1027");
  rows.forEach((row, y) =>
    [...row].forEach((pixel, x) => {
      if (pixel !== ".") rect(x, y + 2, 1, 1, palette[pixel]);
    }),
  );
  return el.toDataURL();
}

export function skyline() {
  const { el, rect, line, grad } = surface(640, 360),
    r = random(1229);
  grad(0, 240, [
    "#100b2c",
    "#251353",
    "#522585",
    "#b83a93",
    "#ff7965",
    "#ffbd72",
  ]);
  for (let i = 0; i < 620; i++) {
    const x = r() * 640,
      y = r() * 170;
    rect(x, y, 1, 1, r() > 0.7 ? "#ffdaa9" : "#ad99fb83");
    if (i % 43 === 0) {
      rect(x - 1, y, 3, 1, "#fff0b8");
      rect(x, y - 2, 1, 5, "#fff0b8");
    }
  }
  for (let i = 0; i < 310; i++) {
    const x = r() * 640,
      y = 100 + r() * 116;
    rect(
      x,
      y,
      3 + r() * 55,
      1 + r() * 2,
      r() > 0.45 ? "#ffae8822" : "#44166422",
    );
  }
  // A striped disc hanging above the harbor.
  for (let y = -45; y <= 45; y++) {
    const x = Math.sqrt(45 ** 2 - y * y);
    if (y < -8 || (y + 8) % 7 > Math.floor((y + 10) / 10))
      rect(
        465 - x,
        178 + y,
        x * 2,
        1,
        y < -12
          ? "#fff1ae"
          : y < 9
            ? "#ffca72"
            : y < 26
              ? "#ff975e"
              : "#ff6168",
      );
  }
  for (let x = 0; x < 640; x++) {
    const y = 202 + Math.sin(x / 28) * 10 + Math.sin(x / 8) * 3 + r() * 3;
    rect(x, y, 1, 240 - y, "#992a78");
  }
  for (let layer = 0; layer < 3; layer++) {
    const col = ["#692276", "#351660", "#180f39"][layer];
    for (let x = -3; x < 640;) {
      const w = Math.floor(5 + r() * (10 + layer * 6)),
        h = Math.floor(8 + r() * 34 + Math.abs(x - 320) * r() * 0.28);
      const y = 241 - h + layer * 5;
      rect(x, y, w, 250 - y, col);
      rect(x + 2, y - 3, w - 4, 4, col);
      if (r() > 0.4) {
        rect(x + w / 2, y - 11, 1, 11, col);
        rect(x + w / 2, y - 11, 1, 1, "#ffa0aa");
      }
      rect(x, y, 1, 241 - y, "#ff669944");
      const light = ["#ffba78", "#ff6497", "#70d4ff", "#9974ff"][
        Math.floor(r() * 4)
      ];
      for (let a = 2; a < w - 2; a += 3)
        for (let b = y + 3; b < 239; b += 4)
          if (r() > 0.58) rect(x + a, b, 2, 2, r() > 0.6 ? light : "#ac68ec55");
      if (w > 13 && r() > 0.47) {
        rect(x + 1, y, 2, Math.min(240 - y, 24), light);
        rect(x, y, 4, Math.min(240 - y, 24), light + "44");
        rect(x + 1, y, w - 2, 1, light);
      }
      x += w + Math.floor(r() * 4);
    }
  }
  grad(240, 120, ["#77368d", "#49207a", "#211343", "#140d2c"]);
  for (let i = 0; i < 2400; i++) {
    const x = r() * 640,
      y = r() ** 1.5 * 115;
    const col =
      Math.abs(x - 466) < 15 + y * 0.55
        ? "#ff959988"
        : Math.sin(x * 0.056) > 0
          ? "#f65bad4d"
          : "#8bbcff44";
    rect(
      x,
      240 + y,
      1 + r() * (3 + y * 0.18),
      1,
      r() > 0.36 ? col : "#160d3844",
    );
  }
  // Suspension bridge and reflected edge lights.
  for (const x of [59, 175, 523, 612]) {
    rect(x, 197, 4, 53, "#190d36");
    rect(x, 196, 4, 2, "#fe6574");
    for (let k = -55; k < 56; k++) {
      const y = 198 + Math.sqrt(Math.abs(k) * 13);
      rect(x + k, y, 1, 1, "#1f0d37");
      if (k % 6 === 0) rect(x + k, y, 1, 228 - y, "#1f0d37");
    }
  }
  rect(0, 226, 640, 4, "#190d36");
  for (let x = 0; x < 640; x += 5) rect(x, 226, 2, 1, "#ffe6aa");
  // Foreground boardwalk.
  rect(0, 329, 640, 31, "#100b24");
  for (let y = 329; y < 360; y += 7) rect(0, y, 640, 1, "#342052");
  for (let x = -300; x < 980; x += 42)
    line(x, 329, 320 + (x - 320) * 1.22, 359, "#07071d", 2);
  for (const side of [-1, 1]) {
    function palm(x: number, y: number, s: number) {
      const ink = "#100b27";
      for (let k = 0; k < 235; k++) {
        const a = x - side * (k * 0.32 + k * k * 0.0008) * s;
        rect(a, y + k * s, (5 + k * 0.052) * s, 2, ink);
      }
      for (let j = 0; j < 15; j++) {
        const dir = j % 2 ? 1 : -1,
          L = 25 + r() * 78,
          up = j * 6 - 20;
        for (let t = 0; t < 1; t += 0.007) {
          const xx = x + dir * L * t * s,
            yy = y + (62 * t * t - up * t) * s;
          rect(xx, yy, 2, 3, ink);
          if (r() > 0.4)
            line(
              xx,
              yy,
              xx + dir * (7 + 8 * r()) * s,
              yy + (6 + 16 * r()) * (1 - t * 0.6) * s,
              ink,
              2,
            );
        }
      }
    }
    palm(320 + side * 249, 130, 1.05);
    palm(320 + side * 223, 223, 0.6);
    for (let i = 0; i < 80; i++) {
      const x = 320 + side * (205 + r() * 125),
        y = 332 - r() * (Math.abs(x - 320) - 185) * 0.34;
      rect(x, y, 9, 340 - y, "#0d0924");
      line(x, y, x + side * (r() - 0.6) * 32, y - r() * 27, "#0d0924", 3);
    }
  }
  return el;
}

export function felt() {
  const { el, c, rect } = surface(620, 268),
    r = random(19);
  function oval(d: number, col: string) {
    const radius = 128 - d;
    for (let y = -radius; y <= radius; y++) {
      const edge = 182 + Math.sqrt(radius * radius - y * y);
      rect(310 - edge, 130 + y, edge * 2, 1, col);
    }
  }
  c.translate(0, 7);
  oval(0, "#09091d");
  c.translate(0, -7);
  [
    "#130c29",
    "#52335d",
    "#ca8058",
    "#ffc76a",
    "#6a3746",
    "#492642",
    "#321c37",
    "#29152c",
    "#cb8550",
    "#ffcd7d",
    "#2b1336",
    "#0a2632",
    "#0d3f41",
    "#115951",
    "#15685b",
  ].forEach((col, i) => oval(i, col));
  oval(19, "#105a4c");
  oval(23, "#478065");
  oval(24, "#0f594d");
  oval(26, "#30694d");
  oval(27, "#105b50");
  const g = c.createRadialGradient(310, 128, 15, 310, 128, 275);
  g.addColorStop(0, "#25997085");
  g.addColorStop(1, "#02233155");
  c.globalCompositeOperation = "source-atop";
  c.fillStyle = g;
  c.fillRect(0, 0, 620, 268);
  // Inlaid rail studs and a warm rim along the playing surface.
  for (let j = 0; j < 2; j++) {
    for (let x = 142; x < 494; x += 46) {
      const y = j ? 251 : 8;
      rect(x - 3, y, 7, 2, "#221528");
      rect(x - 2, y, 5, 1, "#ffc488");
      rect(x, y - 1, 1, 3, "#fff1b3");
    }
    for (let i = -5; i <= 5; i++) {
      const t = i * 0.24,
        x = 310 + (j ? 1 : -1) * (182 + 120 * Math.cos(t)),
        y = 130 + 120 * Math.sin(t);
      rect(x - 2, y - 2, 5, 5, "#301733");
      rect(x - 1, y - 1, 3, 3, "#eea968");
      rect(x - 1, y - 1, 2, 1, "#fff2ae");
    }
  }
  for (let x = 0; x < 620; x += 2) {
    for (let y = 32; y < 229; y += 3)
      if (x > 126 && x < 496) rect(x + (y % 2), y, 1, 1, "#8dffbd08");
  }
  for (let k = 0; k < 24000; k++)
    rect(r() * 620, r() * 260, 1, 1, k % 2 ? "#fff2a60b" : "#1005290f");
  return el;
}
