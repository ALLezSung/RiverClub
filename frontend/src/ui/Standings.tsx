import { type Result } from "../types";

export function PixelCup() {
  return (
    <svg
      className="pixel-cup"
      viewBox="0 0 24 24"
      shapeRendering="crispEdges"
      aria-hidden="true"
      fill="none"
    >
      <path
        fill="#1a102d"
        d="M4 1h16v2h4v7h-2v2h-2v1h-3v2h-2v2h3v2h2v5H4v-5h2v-2h3v-2H7v-2H4v-1H2v-2H0V3h4z"
      />
      <path fill="#d96939" d="M1 4h22v5h-2v2h-2v1H5v-1H3V9H1z" />
      <path fill="#ffca4e" d="M1 4h22v4h-1v1h-2v1H4V9H2V8H1z" />
      <path fill="#392044" d="M3 6h18v2h-2v1H5V8H3z" />
      <path
        fill="#bd4e37"
        d="M5 2h14v3h-1v6h-1v2h-2v1h-1v3h2v2H8v-2h2v-3H9v-1H7v-2H6V5H5z"
      />
      <path
        fill="#ff9a35"
        d="M6 4h12v6h-2v2h-2v1h-1v4h2v1H9v-1h2v-4H9v-1H8v-2H6z"
      />
      <path
        fill="#ffdb5e"
        d="M6 5h10v5h-1v1h-2v1H9v-1H8v-1H7V9H6zM5 2h14v2H5zM11 14h1v3h-1z"
      />
      <path
        fill="#fff5bd"
        d="M5 2h12v1H5zM7 5h2v4H7zM9 10h1v1H9zM1 4h3v1H1zM20 4h2v1h-2z"
      />
      <path
        fill="#7d3449"
        d="M11 5h2v1h1v1h1v2h-2v1h-2V9H9V7h1V6h1zM10 10h4v1h-4z"
      />
      <path fill="#8361a8" d="M7 18h10v2h2v3H5v-3h2z" />
      <path fill="#493063" d="M7 19h10v1h2v3H5v-2h2z" />
      <path fill="#ffcb52" d="M9 20h6v2H9z" />
      <path fill="#fff2ab" d="M9 20h5v1H9z" />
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
          .map((seat) => (
            <div className="ranking" key={seat.name}>
              <span>#{seat.rank || 1}</span>
              {seat.name}
              <small>{seat === seats[0] ? "YOU" : ""}</small>
            </div>
          ))}
    </>
  );
}
