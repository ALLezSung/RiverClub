import { useContext, useLayoutEffect, useRef, useState } from "react";
import { Cue, Game, State } from "../types";
import { Preferences } from "../ui/Preferences";
import { mixer } from "./mixer";
import { Clock } from "./clock";
import { measureBets, Point, Stage } from "./stage";
import { compose, type Payout } from "./choreography";

// The rules engine settles once. Use its exact per-seat awards to expose
// the current winners on announcement and their stacks only on landing.
function publicPayout(g: Game, cues?: Cue[], payout?: Payout): Game {
  if (
    !g.done ||
    !g.show ||
    !cues?.some((c) => c.kind === "award") ||
    payout?.phase === "done" ||
    (payout && g.pots.length === 1)
  )
    return g;
  const announced = payout?.pool ?? -1;
  const won = g.seats.map(() => 0);
  const chips = g.seats.map((v) => v.chips - v.won);
  for (const cue of cues) {
    if (cue.kind !== "award" || cue.pool > announced) continue;
    for (const a of cue.awards) {
      won[a.seat] += a.amount;
      if (cue.pool < announced || payout?.phase === "landed")
        chips[a.seat] += a.amount;
    }
  }
  return {
    ...g,
    over: false,
    pots: g.pots.map((p, i) => (i <= announced ? p : { ...p, winners: [] })),
    seats: g.seats.map((v, i) => ({
      ...v,
      rank: v.playing ? 0 : v.rank,
      label: payout ? v.label : "",
      chips: chips[i],
      won: won[i],
    })),
  };
}

export function useTheatre(s: State) {
  const prefs = useContext(Preferences);
  const rail = useRef<HTMLDivElement>(null);
  const clock = useRef<Clock | undefined>(undefined);
  const last = useRef<Game | undefined>(undefined);
  const bets = useRef(new Map<number, Point>());
  const [batch, play] = useState<Cue[]>();
  const consumed = useRef("");
  const skipping = useRef<number | undefined>(undefined);
  // A settlement can trigger passive effects before the layout state's
  // second render. Reserve the batch now to avoid a one-frame podium.
  const incoming =
    consumed.current !== s.version &&
    skipping.current !== s.game!.hand &&
    !s.fast &&
    !document.hidden &&
    s.cues?.some((c) => c.kind === "award")
      ? s.cues
      : undefined;
  const playing = !!(batch || incoming);
  const [active, focus] = useState<Payout>();
  const payout = incoming ? undefined : active;
  const g = s.game!;
  const view = publicPayout(g, incoming || batch, payout);
  const skip = () => {
    clock.current?.stop();
    mixer.stopShots();
  };
  // The server may send another street before it receives a skip. Accept
  // the authoritative state, but suppress this hand's remaining cues.
  const skipRunout = async (send: () => Promise<boolean>) => {
    skipping.current = g.hand;
    skip();
    if (!(await send()) && skipping.current === g.hand)
      skipping.current = undefined;
  };
  useLayoutEffect(() => {
    const hide = () => {
      if (document.hidden) skip();
    };
    document.addEventListener("visibilitychange", hide);
    return () => {
      document.removeEventListener("visibilitychange", hide);
      clock.current?.stop(false);
      mixer.stopShots();
    };
  }, []);
  useLayoutEffect(() => {
    clock.current?.configure(prefs);
  }, [prefs]);
  useLayoutEffect(() => {
    consumed.current = s.version;
    const prior = last.current;
    last.current = g;
    const previous = prior?.hand === g.hand ? bets.current : undefined;
    bets.current = rail.current ? measureBets(rail.current) : new Map();
    if (skipping.current !== g.hand) skipping.current = undefined;
    if (
      skipping.current === g.hand ||
      s.fast ||
      document.hidden ||
      s.cues?.some((v) => v.kind === "skip")
    ) {
      skip();
      return;
    }
    if (!s.cues?.length || !rail.current) {
      // A reconnect may have missed a street, settlement or whole hand.
      // Acknowledging a save or a star on the same hand keeps the timeline.
      if (
        prior &&
        (prior.hand !== g.hand ||
          prior.street !== g.street ||
          prior.done !== g.done ||
          prior.events.length !== g.events.length)
      )
        skip();
      return;
    }
    clock.current?.stop(false);
    const stage = new Stage(
      rail.current,
      g,
      prefs.ink,
      prefs.decor,
      new Map([...(previous ?? []), ...bets.current]),
    );
    clock.current = stage.clock;
    focus(undefined);
    compose(stage, s.cues, prior, focus);
    play(s.cues);
    stage.clock.play(prefs, () => {
      play(undefined);
      focus(undefined);
    });
  }, [s.version]);
  const finished = payout?.phase === "done";
  const best =
    playing && !finished
      ? (payout?.awards ?? []).flatMap((a) => g.best?.[a.seat] || [])
      : Object.values(g.best || {}).flat();
  return {
    rail,
    skip,
    skipRunout,
    playing,
    best,
    payout: finished ? undefined : payout,
    view,
    settling: view !== g,
  };
}
