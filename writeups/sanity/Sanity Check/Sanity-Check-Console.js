/*
 * BYPASS CTF 2026–27 | Sanity Check
 * Companion to the revised writeup. Review and run this file once in the
 * game tab's browser console. Loading it only defines the helpers.
 *
 * Call sanity.check() with the game field open. A remaining value of 0
 * means the digit sum is 67. Check the game cards for the other clues.
 * Use sanity.stop() to cancel a timer, including before reloading this file.
 * Only one timed helper runs at a time.
 *
 * The example values below are from one run. Substitute your own values.
 * The planner assumes 131 characters, V-VII and sacrificed letters N and Q.
 */

// Page 3 | Check the entry with sanity.check() and count symbols with sanity.chars(text).
globalThis.sanity = {
  box() {
    const el = document.querySelector("main textarea#entry");
    if (!el || el.disabled || el.readOnly || !el.getClientRects().length)
      throw Error("Open the editable game entry first.");
    return el;
  },
  chars(s) {
    const it = new Intl.Segmenter("en", {granularity: "grapheme"});
    return Array.from(it.segment(s), p => p.segment);
  },
  check(s = this.box().value) {
    const a = this.chars(s), n = a.length;
    const sum = (s.match(/[0-9]/g) || []).reduce((t,d) => t + Number(d), 0);
    let prime = n >= 2;
    for (let i = 2; i*i <= n; i++) if (n % i === 0) prime = false;
    return {
      length: n, digitSum: sum, remaining: 67 - sum,
      prime, includesLength: s.includes(String(n)),
      romans: s.match(/[IVXLCDM]+/g) || [], hasNOrQ: /[nq]/i.test(s),
      fourInRow: a.some((c,i) =>
        i >= 3 && a.slice(i-3,i).every(x => x === c))
    };
  },
  stop() { clearInterval(this.timer); },
  watch(step, ms, interval = 40) {
    this.stop();
    const end = performance.now() + ms;
    this.timer = setInterval(() => {
      try {
        if (performance.now() >= end || step()) this.stop();
      } catch (err) {
        this.stop();
        console.warn(err.message);
      }
    }, interval);
  }
};

// Pages 5–6 | Run sanity.clean() just before adding the caterpillar.
// It removes one trailing pile within 15 seconds. To check the letter choice,
// run sanity.box().value.match(/[nq]/gi) || [] and look for an empty list.
sanity.patch = function (find, replacement) {
  const el = this.box(), old = el.value;
  if (!find || old.split(find).length !== 2)
    throw Error("The text to replace must occur exactly once.");
  const i = old.indexOf(find), end = i + find.length;
  const next = old.slice(0,i) + replacement + old.slice(end);
  const r = this.check(next), bugs = "\u{1F41B}";
  if (r.length < 17 || r.length > 131 || r.romans.join("|") !== "V|VII")
    throw Error("Check the length and the Roman numerals.");
  if (old.includes(bugs) && !next.includes(bugs))
    throw Error("Keep the caterpillar.");
  el.focus();
  el.setRangeText(replacement, i, end, "end");
  el.dispatchEvent(new Event("input", {bubbles: true}));
  return r;
};
sanity.clean = function () {
  this.watch(() => {
    const pile = this.box().value.match(/(?:\u{1F4A9})+$/u);
    if (!pile) return false;
    this.patch(pile[0], "");
    return true;
  }, 15000, 80);
};

// Page 8 | Calculate the slot first. Check early.report before editing.
// const oldPad = " -098997";
// const layout = sanity.box().value.replace(oldPad, "#d14ffd~");
// const early = sanity.plan(layout);
// console.log(early.slot, early.report);
// sanity.patch(oldPad, "#d14ffd" + early.slot);
//
// When rule 26 opens, use the time shown on the card.
// const timed = sanity.plan(layout, "09:05");
// sanity.patch(early.slot, timed.slot);
sanity.plan = function (layout, time = "", word = "zzyy", token = "ppkk") {
  if (layout.split("~").length !== 2) throw Error("Use one tilde.");
  if (time && !/^([01]\d|2[0-3]):[0-5]\d$/.test(time))
    throw Error("Use the time on the card in HH:MM format.");
  if (!/^[a-z]{4}$/.test(word) || !/^[a-z0-9]{4}$/.test(token))
    throw Error("Check the Morse word and token.");
  const slot = pad => "131" + time + pad + word + token;
  const base = this.check(layout.replace("~", slot("")));
  const n = 131 - base.length, total = base.remaining;
  if (n < 0 || total < 0 || total > n*9)
    throw Error("The spare positions cannot hold this digit sum.");
  const failed = new Set();
  function fill(left, places, last = -1, run = 0) {
    if (left < 0 || left > 9*places) return null;
    if (!places) return "";
    const key = [left,places,last,run].join(",");
    if (failed.has(key)) return null;
    for (let d = Math.floor(left/places); d <= 9 && d <= left; d++) {
      if (d === last && run === 3) continue;
      const rest = fill(left-d, places-1, d, d === last ? run+1 : 1);
      if (rest !== null) return String(d) + rest;
    }
    failed.add(key);
    return null;
  }
  const pad = fill(total,n);
  if (pad === null) throw Error("Free another position.");
  const text = layout.replace("~", slot(pad)), report = this.check(text);
  if (report.length !== 131 || report.remaining || report.fourInRow ||
      report.hasNOrQ || report.romans.join("|") !== "V|VII")
    throw Error("Check repeats, N/Q, length and Roman numerals.");
  return {text, slot: slot(pad), pad, report};
};

// Pages 9–10 | Run sanity.morse() and choose the saved WAV.
// After confirming the decoded word, use your own result in place of pbpv.
// sanity.patch("zzyy", "pbpv");
sanity.decode = function (samples, rate) {
  const abc = (".- -... -.-. -.. . ..-. --. .... .. .--- -.- .-.. -- " +
    "-. --- .--. --.- .-. ... - ..- ...- .-- -..- -.-- --..").split(" ");
  const width = Math.round(rate * 0.005), levels = [];
  for (let i = 0; i < samples.length; i += width) {
    let power = 0;
    const end = Math.min(i + width, samples.length);
    for (let j = i; j < end; j++) power += samples[j] ** 2;
    levels.push(Math.sqrt(power / width));
  }
  const sorted = [...levels].sort((a,b) => a-b);
  const threshold = 0.52 * sorted[Math.floor(0.95 * sorted.length)];
  const pulses = [];
  for (let i = 0; i < levels.length; i++) {
    if (levels[i] <= threshold) continue;
    const last = pulses.at(-1);
    if (last && i - last.end <= 4) last.end = i + 1;
    else pulses.push({start: i, end: i+1});
  }
  let code = "", end = 0;
  for (const pulse of pulses) {
    const ms = (pulse.end - pulse.start) * 5;
    if (ms < 30) continue;
    if (code && (pulse.start - end)*5 >= 200) code += " ";
    code += ms < 160 ? "." : "-";
    end = pulse.end;
  }
  const word = code.split(" ").map(c => {
    const i = abc.indexOf(c);
    return i < 0 ? "?" : String.fromCharCode(97+i);
  }).join("");
  return {code, word, checkByEar: !/^[a-z]{4}$/.test(word)};
};
sanity.morse = function () {
  const input = document.createElement("input");
  input.type = "file";
  input.accept = ".wav,audio/wav";
  input.onchange = async () => {
    const file = input.files[0];
    if (!file) return;
    const ctx = new OfflineAudioContext(1, 1, 16000);
    const audio = await ctx.decodeAudioData(await file.arrayBuffer());
    console.log(this.decode(audio.getChannelData(0), audio.sampleRate));
  };
  input.click();
};

// Pages 10–11 | Click Start Target, then run sanity.aim() while the marker moves.
// After three hits, stop the timer and use the token shown in your run.
// sanity.stop();
// sanity.patch("ppkk", "xfhz");
// sanity.check();
sanity.track = function ({data, width:w, height:h}) {
  let best = null;
  for (let y = Math.floor(0.36*h); y < 0.82*h; y++) {
    let left = w, right = -1, a = w, b = -1, green = 0;
    for (let x = 0; x < w; x++) {
      const i = 4*(y*w+x), r = data[i], g = data[i+1], bl = data[i+2];
      if (g > 140 && r < 95 && g > bl+38) {
        left = Math.min(left,x); right = x; green++;
      }
      if (r > 190 && g > 145 && bl < 105) { a = Math.min(a,x); b = x; }
    }
    const span = right - left + 1;
    if (green < w*0.08 || span > w*0.45 || b < 0 || b-a > w*0.08) continue;
    if (!best || span > best.span)
      best = {x: (a+b)/2, center: (left+right)/2, span};
  }
  return best;
};
sanity.aim = function (lead = 0) {
  const main = document.querySelector("main");
  const bars = [...main.querySelectorAll("canvas")].filter(c =>
    c.getClientRects().length && c.width > 3*c.height);
  if (bars.length !== 1) throw Error("Keep one target bar visible.");
  const c = bars[0], ctx = c.getContext("2d");
  if (!ctx) throw Error("No readable 2D canvas.");
  let prev = null, next = 0, shots = 0;
  this.watch(() => {
    const hit = [...main.querySelectorAll("button")].find(b =>
      b.getClientRects().length && b.innerText.trim() === "Hit Target!");
    if (!hit || !c.isConnected || shots >= 12) return true;
    const t = performance.now();
    if (hit.disabled || t < next) { prev = null; return; }
    const row = this.track(ctx.getImageData(0,0,c.width,c.height));
    const old = prev;
    prev = row && {...row,t};
    if (!row || !old || t-old.t > 100 || t === old.t) return;
    const v = (row.x - old.x)/(t - old.t);
    const error = Math.abs(row.x + v*lead - row.center);
    if (Math.abs(v) > 0.02 && error < row.span/4) {
      hit.click(); shots++; next = t + 700; prev = null;
    }
  }, 30000, 16);
};

// Pages 12 and 14 | Rotation and arrow examples
// sanity.rotate([2, 8, 1, 9, 6, 3], 1).join("")
// sanity.reaction("↓", "Turn right 90°")
sanity.rotate = function (path, turns, reverse = false) {
  const result = path.map(k => {
    let x = (k-1)%3, y = Math.floor((k-1)/3);
    for (let n = (turns%4+4)%4; n > 0; n--) [x,y] = [2-y,x];
    return 1 + 3*y + x;
  });
  return reverse ? result.reverse() : result;
};
sanity.reaction = function (arrow, instruction) {
  const arrows = "\u2191\u2192\u2193\u2190";
  const i = arrows.indexOf(arrow);
  const d = /opposite/i.test(instruction) ? 2 :
            /left/i.test(instruction) ? -1 :
            /right/i.test(instruction) ? 1 :
            /follow/i.test(instruction) ? 0 : null;
  if (i < 0 || d === null) throw Error("Unknown arrow prompt.");
  return arrows[(i+d+4)%4];
};

// Page 13 | Run sanity.round() before each final round, then click Start round.
// The timer expires after 60 seconds.
sanity.round = function () {
  const root = document.querySelector("main");
  const buttons = () => [...root.querySelectorAll("button")].filter(b =>
    b.getClientRects().length && getComputedStyle(b).visibility !== "hidden");
  if (!buttons().some(b => /start round/i.test(b.innerText)))
    throw Error("Run this just before Start round.");
  let memory = [], last = "", answer = [];
  this.watch(() => {
    const s = root.innerText, btn = buttons();
    if (/start round|game over|sanity check passed/i.test(s))
      return memory.length > 0;
    if (/remember the path/i.test(s)) {
      const grid = [...root.querySelectorAll("*")].find(e =>
        e.children.length === 9 && [...e.children].every(tile => {
          const r = tile.getBoundingClientRect();
          return r.width > 20 && Math.abs(r.width-r.height) < 30;
        }));
      if (!grid) return;
      const seq = [...grid.children].map((el,i) => [+el.innerText,i+1])
        .filter(([n]) => n > 0).sort((a,b) => a[0]-b[0]);
      const size = Number(s.match(/read from 1 to (\d+)/i)?.[1]);
      if (seq.length === size && seq.every(([k],i) => k === i+1))
        memory = seq.map(([,p]) => p);
      return;
    }
    const cue = s.match(/REACTION\s+(\d+)\s*\/\s*\d+\s+([^\n]+)\s+(\S)/i);
    if (cue && last !== "r"+cue[1]) {
      if (!memory.length) throw Error("Missed the board.");
      const wanted = this.reaction(cue[3],cue[2]);
      const key = btn.find(b => b.innerText.trim() === wanted);
      if (key && !key.disabled) { last = "r"+cue[1]; key.click(); }
      return;
    }
    const p = s.match(/(First to last|Last to first)\D+(\d+)\s*\/\s*(\d+)/i);
    if (!p || !memory.length || last === "t"+p[2]) return;
    const i = Number(p[2]);
    if (i >= memory.length) return true;
    if (!answer.length) {
      const d = /no rotation/i.test(s) ? 0 : /180/.test(s) ? 2 :
        /counter.?clockwise|anti.?clockwise/i.test(s) ? -1 :
        /clockwise/i.test(s) ? 1 : null;
      if (d === null || memory.length !== +p[3]) throw Error("Check grid.");
      answer = this.rotate(memory, /270/.test(s) ? -d : d, /^last/i.test(p[1]));
    }
    const key = btn.find(b => !b.disabled &&
      b.innerText.trim() === String(answer[i]));
    if (!key) return;
    last = "t"+p[2]; key.click();
    return i+1 === answer.length;
  }, 60000, 35);
};
