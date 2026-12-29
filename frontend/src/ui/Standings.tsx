import { type Result } from "../types";

// Gold, silver, bronze, then the five ribbon colours in placement order.
const palettes = [
  ["#fff5bd", "#ffdb5e", "#ff9a35", "#bd4e37", "#7d3449"],
  ["#ffffff", "#d9f1ff", "#94b9e5", "#5670a8", "#354672"],
  ["#ffdfad", "#ffa66b", "#d67344", "#95412e", "#602d37"],
  ["#cefffa", "#6be4db", "#4abaa9", "#298186", "#1d505c"],
  ["#e6e2ff", "#bd9cfe", "#8d70dc", "#644ab4", "#402e72"],
  ["#ffdedf", "#fb9cc7", "#d16d9c", "#914c75", "#602c51"],
  ["#c4e6ff", "#8cbcfa", "#5b85d5", "#455fac", "#2c3f74"],
  ["#dfdef8", "#acaacb", "#8182a5", "#605c82", "#414060"],
];

export function PixelCup({ rank }: { rank: number }) {
  const palette = palettes[rank - 1];
  if (!palette) return null;
  const [shine, light, tone, shade, ink] = palette;
  return (
    <svg
      className="pixel-cup"
      viewBox="0 0 24 24"
      shapeRendering="crispEdges"
      aria-hidden="true"
      fill="none"
    >
      {rank <= 3 ? (
        <>
          <path
            fill="#1a102d"
            d="M4 1h16v2h4v7h-2v2h-2v1h-3v2h-2v2h3v2h2v5H4v-5h2v-2h3v-2H7v-2H4v-1H2v-2H0V3h4z"
          />
          <path fill={shade} d="M1 4h22v5h-2v2h-2v1H5v-1H3V9H1z" />
          <path fill={light} d="M1 4h22v4h-1v1h-2v1H4V9H2V8H1z" />
          <path fill="#392044" d="M3 6h18v2h-2v1H5V8H3z" />
          <path
            fill={shade}
            d="M5 2h14v3h-1v6h-1v2h-2v1h-1v3h2v2H8v-2h2v-3H9v-1H7v-2H6V5H5z"
          />
          <path
            fill={tone}
            d="M6 4h12v6h-2v2h-2v1h-1v4h2v1H9v-1h2v-4H9v-1H8v-2H6z"
          />
          <path
            fill={light}
            d="M6 5h10v5h-1v1h-2v1H9v-1H8v-1H7V9H6zM5 2h14v2H5zM11 14h1v3h-1z"
          />
          <path
            fill={shine}
            d="M5 2h12v1H5zM7 5h2v4H7zM9 10h1v1H9zM1 4h3v1H1zM20 4h2v1h-2z"
          />
          <path
            fill={ink}
            d="M11 5h2v1h1v1h1v2h-2v1h-2V9H9V7h1V6h1zM10 10h4v1h-4z"
          />
          <path fill="#8361a8" d="M7 18h10v2h2v3H5v-3h2z" />
          <path fill="#493063" d="M7 19h10v1h2v3H5v-2h2z" />
          <path fill={light} d="M9 20h6v2H9z" />
          <path fill={shine} d="M9 20h5v1H9z" />
        </>
      ) : (
        <>
          <path
            fill="#1a102d"
            d="M5 12h14v4h1v3h1v3h1v2h-4v-1h-2v1h-3v-4h-2v4H8v-1H6v1H2v-2h1v-3h1v-3h1z"
          />
          <path
            fill={shade}
            d="M6 12h12v4h1v3h1v3h-2v-1h-2v1h-2v-6h-4v6H8v-1H6v1H4v-3h1v-3h1z"
          />
          <path fill={tone} d="M5 15h2v4H6v2H4v-2h1zM17 15h2v4h1v2h-2v-2h-1z" />
          <path
            fill="#1a102d"
            d="M8 0h8v1h2v2h2v2h2v8h-2v2h-2v2h-2v2H8v-2H6v-2H4v-2H2V5h2V3h2V1h2z"
          />
          <path
            fill={tone}
            d="M8 1h8v1h2v2h1v2h2v6h-2v2h-2v2h-2v1H9v-1H7v-2H5v-2H3V6h2V4h1V2h2z"
          />
          <path fill={light} d="M8 1h8v1h2v1H8v2H6v3H5v4H3V6h2V4h1V2h2z" />
          <path fill={shine} d="M8 1h6v1H8zM5 4h2v2H5z" />
          <path
            fill={ink}
            d="M9 3h6v1h2v2h2v6h-2v2h-2v1H9v-1H7v-2H5V6h2V4h2z"
          />
          <path
            fill={shine}
            d="M11 4h2v2h1v1h4v2h-2v1h-1v2h1v3h-2v-2h-1v-1h-2v1h-1v2H8v-3h1v-2H8V9H6V7h4V6h1z"
          />
          <path fill={light} d="M9 10h6v2h1v3h-2v-2h-1v-1h-2v1h-1v2H8v-3h1z" />
        </>
      )}
    </svg>
  );
}

export function Standings({
  hand,
  seats,
  final = true,
}: Result & { final?: boolean }) {
  const rank = seats[0].rank || 1;
  return (
    <>
      <div className="result-heading">
        <h1>{rank === 1 ? "你赢得了冠军！" : "最终排名 #" + rank}</h1>
        <p>
          第 {hand} 手 · {seats.length} 人桌
        </p>
      </div>
      {final &&
        seats
          .slice()
          .sort((a, b) => a.rank - b.rank)
          .map((seat) => {
            const place = seat.rank || 1;
            return (
              <div className="ranking" key={seat.name}>
                <span>
                  <PixelCup rank={place} />#{place}
                </span>
                {seat.name}
                <small>{seat === seats[0] ? "YOU" : ""}</small>
              </div>
            );
          })}
    </>
  );
}
