"""Derive the game's looping PCM and sample bank from the four original Sound takes.

Developer-only. No audio tools, Sound account or external files needed to play.
Use a folder with the 48, 80, 43.2 and 24 second source WAVs as the argument.
"""

import json
import math
import sys
import wave
from array import array
from pathlib import Path

RATE = 24000
OUT = Path(__file__).resolve().parents[1] / "frontend/public/audio"


def read(root, duration):
    path = next(root.glob(f"music-{duration}s-*.wav"))
    with wave.open(str(path), "rb") as w:
        assert w.getparams()[:3] == (2, 2, 48000)
        return array("h", w.readframes(w.getnframes()))


def save(name, pcm):
    with wave.open(str(OUT / (name + ".wav")), "wb") as w:
        w.setparams((2, 2, RATE, 0, "NONE", ""))
        w.writeframes(pcm.tobytes())


def db(pcm):
    return round(
        10 * math.log10(max(1, sum(a * a for a in pcm) / len(pcm)) / 32768**2), 2
    )


def render(pcm, seconds, offset=0, rate=1, fade=0, target=-16):
    n = round(seconds * RATE)
    k = round(fade * RATE)
    out = array("h")

    # Read beyond one full phrase into the following repeat. Cross-fade the
    # first downbeat into its matching phrase so the wrap remains continuous.
    def at(pos, ch):
        index = pos * 2 * rate + offset * 48000
        m = int(index)
        r = index - m
        start = 2 * m + ch
        return 0.5 * ((1 - r) * pcm[start] + pcm[start + 2] + r * pcm[start + 4])

    for i in range(n):
        t = 0.5 - 0.5 * math.cos(math.pi * i / k) if k and i < k else 1
        for ch in (0, 1):
            a = at(i, ch)
            if i < k:
                a = t * a + (1 - t) * at(i + n, ch)
            if not fade:
                a *= min(1, i / 42, (n - 1 - i) / 280)
            out.append(round(a))
    gain = min(29500 / max(1, max(map(abs, out))), 10 ** ((target - db(out)) / 20))
    return array("h", (round(x * gain) for x in out))


def prepare(root):
    OUT.mkdir(exist_ok=True, parents=True)
    report = {}
    for name, length, bpm, bars, speed, fade in [
        ("neon", 48, 90, 16, 1, 0.26),
        ("velvet", 80, 84, 24, 1, 0.32),
        ("podium", 43.2, 100, 12, 100 / 90, 0.26),
    ]:
        audio = render(
            read(root, length), 240 * bars / bpm, rate=speed, fade=fade, target=-17
        )
        save(name, audio)
        jump = max(abs(audio[-2 + i] - audio[i]) for i in (0, 1))
        report[name] = dict(
            bpm=bpm,
            bars=bars,
            seconds=round(len(audio) / (RATE * 2), 5),
            peak=max(map(abs, audio)),
            rms_db=db(audio),
            seam_delta=jump,
        )
    master = read(root, 24)
    bank = array("h")
    clips = {}
    for name, start, seconds in [
        ("shuffle", 0, 1.04),
        ("slide", 4, 0.26),
        ("flip", 7.90, 0.27),
        ("chip", 11.987, 0.18),
        ("sweep", 13.26, 0.40),
        ("thud", 13.97, 0.52),
        ("click", 15.993, 0.16),
        ("ping", 17.99, 0.18),
        ("spark", 19.985, 1.40),
    ]:
        sample = render(master, seconds, offset=start, target=-15)
        assert max(map(abs, sample)) > 2000
        clips[name] = [len(bank) / (RATE * 2), seconds]
        bank.extend(sample)
        bank.extend(array("h", [0]) * 2400)
    save("foley", bank)
    (OUT / "clips.json").write_text(
        json.dumps(clips, indent=2) + "\n", encoding="utf8", newline="\n"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]))
