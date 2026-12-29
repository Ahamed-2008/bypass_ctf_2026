/* Dead Air II: the nine live rounds in Shut down.
 *
 * Paste into the browser console on the terminal page with Shut down open, then:
 *     await deadAir.next()   // play the current round
 *     deadAir.log            // see what happened
 * Repeat until 9 of 9. Reload the page to remove the script.
 *
 * The server draws each frame as a 400x230 PNG and accepts {x, y, down}.
 * Every round reads the picture, predicts where things will be when the reply
 * arrives, and sends that. Input goes out on a fixed timer because waiting for
 * each reply is too slow on a high-latency link.
 */
(() => {
  const GAP = 130, MAX_IN_FLIGHT = 4, STEP_CAP = 210
  const realFetch = window.fetch.bind(window)
  const idle = {x: 200, y: 115, down: false}
  const log = []
  let config = null, pump = null
  const say = s => log.push(s)

  // ---- transport -----------------------------------------------------------
  function startPump(rev, headers, bot) {
    const P = {last: null, at: 0, raw: -1e9, tau: 0, rtt: 300, done: null, stop: false}
    let flying = 0, waiting = []
    const give = r => { const w = waiting; waiting = []; w.forEach(f => f(r.clone())) }
    P.root = document.querySelector('#scope')
    P.next = () => P.done ? Promise.resolve(P.done.clone()) : new Promise(f => waiting.push(f))
    P.serverNow = () => P.last.raw + (performance.now() - P.at) + P.rtt
    async function send() {
      if (P.stop || flying >= MAX_IN_FLIGHT) return
      flying++
      const sent = performance.now()
      try {
        const r = await realFetch('/api/scope', {method: 'POST', headers,
          body: JSON.stringify({...bot.input(P), rev}), signal: AbortSignal.timeout(4000)})
        if (P.stop) return
        if (!r.ok) return say('HTTP ' + r.status)
        P.rtt = P.rtt * .8 + (performance.now() - sent) * .2
        if (!(r.headers.get('content-type') || '').startsWith('image/png')) {
          const j = await r.clone().json()
          if (j.done) { P.stop = true; P.done = r; say('DONE ' + JSON.stringify({...j, state: undefined})); give(r) }
          return
        }
        const raw = -Number(r.headers.get('x-frame-remaining'))
        const bitmap = await createImageBitmap(await r.clone().blob())
        if (raw <= P.raw) return                       // reply arrived out of order
        const c = document.createElement('canvas')
        c.width = bitmap.width; c.height = bitmap.height
        const g = c.getContext('2d', {willReadFrequently: true})
        g.drawImage(bitmap, 0, 0)
        if (P.raw > -1e8) P.tau += Math.min(STEP_CAP, raw - P.raw)
        P.raw = raw
        P.last = {t: P.tau, raw, W: c.width, H: c.height, D: g.getImageData(0, 0, c.width, c.height).data}
        P.at = performance.now()
        bot.frame(P.last)
        give(r)
      } catch (e) { say('ERR ' + e.message) } finally { flying-- }
    }
    send()
    const timer = setInterval(() => {
      if (P.stop || !document.querySelector('#scope')) { P.stop = true; clearInterval(timer) } else send()
    }, GAP)
    return P
  }
  window.fetch = async (...a) => {
    if (!config || !String(a[0]).includes('/api/scope')) return realFetch(...a)
    if (!pump || pump.root !== document.querySelector('#scope'))
      pump = startPump(JSON.parse(a[1].body).rev, a[1].headers, config)
    return pump.next()
  }

  // ---- rounds 1-3: repeaters -----------------------------------------------
  const WALL = {x: [16, 384], y: [46, 214]}
  function seeLights({W, H, D}) {
    const m = new Uint8Array(W * H), blobs = [], stack = []
    let wave = 0, gx = 0, gy = 0, gn = 0
    for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
      const i = 4 * (y * W + x), r = D[i], g = D[i + 1], b = D[i + 2]
      if (y < 28) { if (r > 170 && g > 110 && b < 130 && r > b + 70) wave++; continue }
      if (r > 195 && g > 195 && b > 150) m[y * W + x] = 1
      else if (g > 200 && r < 190 && g > r + 45) { gx += x; gy += y; gn++ }
    }
    for (let p = 0; p < W * H; p++) if (m[p] === 1) {
      let sx = 0, sy = 0, n = 0
      stack.push(p); m[p] = 2
      while (stack.length) {
        const q = stack.pop(), x = q % W, y = (q / W) | 0
        sx += x; sy += y; n++
        for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
          const X = x + dx, Y = y + dy, k = Y * W + X
          if (X >= 0 && Y >= 0 && X < W && Y < H && m[k] === 1) { m[k] = 2; stack.push(k) }
        }
      }
      if (n >= 5) blobs.push({x: sx / n, y: sy / n, n})
    }
    if (gn > 25) blobs.push({x: gx / gn, y: gy / gn, n: 29, marked: true})
    return {wave: wave > 60, blobs}
  }
  // Straight-line motion with a bounce at each wall.
  function predictLight(h, t) {
    const a = h.at(-1), out = {}, dt = t - a.t
    for (const k of ['x', 'y']) {
      const [lo, hi] = WALL[k], at = v => v <= lo + .6 || v >= hi - .6
      const slope = e => {
        let j = e, sign = 0
        while (j > 0) {
          const d = Math.sign(h[j][k] - h[j - 1][k])
          if ((h[e].t - h[j - 1].t > 420 && j < e) || (sign && d && d !== sign)) break
          if (d) sign = d
          j--
          if (at(h[j][k])) break
        }
        return j < e ? (h[e][k] - h[j][k]) / (h[e].t - h[j].t) : 0
      }
      let v = 0
      if (h.length > 1) v = at(a[k])
        ? Math.abs(slope(h.length - (h.length > 2 ? 2 : 1))) * (a[k] <= lo + .6 ? 1 : -1)
        : slope(h.length - 1)
      let p = a[k] + v * dt
      if (p < lo) p = 2 * lo - p
      if (p > hi) p = 2 * hi - p
      out[k] = p
    }
    return out
  }
  // Match all lights at once (minimum total error), so crossings do not swap them.
  function updateTracks(tracks, blobs, t) {
    const marked = blobs.some(b => b.marked)
    const slots = blobs.flatMap(b => b.n > 33 ? [b, {...b, dup: true}] : [b])
    const guess = tracks.map(q => predictLight(q.h, t))
    let states = new Map([[0, {c: 0, a: []}]])
    tracks.forEach((q, i) => {
      const next = new Map()
      const add = (m, c, a) => { const z = next.get(m); if (!z || z.c > c) next.set(m, {c, a}) }
      for (const [m, v] of states) {
        add(m, v.c + 900, [...v.a, -1])
        slots.forEach((s, j) => {
          if (m >> j & 1 || (marked && !!s.marked !== q.target)) return
          const d = (guess[i].x - s.x) ** 2 + (guess[i].y - s.y) ** 2
          if (d < 1600) add(m | 1 << j, v.c + d + (s.dup ? 60 : 0), [...v.a, j])
        })
      }
      states = next
    })
    const best = [...states.values()].sort((a, b) => a.c - b.c)[0]
    tracks.forEach((q, i) => {
      const s = slots[best.a[i]], use = s && s.n > 20 && s.n <= 33 ? s : guess[i]
      q.h.push({t, x: use.x, y: use.y})
      if (q.h.length > 12) q.h.shift()
    })
  }
  function repeater() {
    let tracks = null, wave = false
    return {
      frame(f) {
        const v = seeLights(f)
        wave = v.wave
        if (tracks) updateTracks(tracks, v.blobs, f.t)
        else tracks = v.blobs.map(b => ({h: [{t: f.t, x: b.x, y: b.y}], target: !!b.marked}))
      },
      input(P) {
        const q = tracks && tracks.find(q => q.target)
        if (!q) return {x: -30, y: -30, down: false}
        return {...predictLight(q.h, P.last.t + (performance.now() - P.at) + P.rtt), down: wave}
      },
    }
  }

  // ---- rounds 4-6: crossings -----------------------------------------------
  function seeGates({W, H, D}) {
    const amber = (x, y) => { const i = 4 * (y * W + x); return D[i] > 215 && D[i + 1] > 120 && D[i + 1] < 190 && D[i + 2] > 95 && D[i + 2] < 165 }
    let sx = 0, sy = 0, n = 0
    for (let y = 14; y < H - 2; y++) for (let x = 4; x < 374; x++) {
      const i = 4 * (y * W + x)
      if (D[i] > 225 && D[i + 1] > 215 && D[i + 2] > 170) { sx += x; sy += y; n++ }
    }
    const wall = [], gates = []
    for (let x = 45; x < 370; x++) { let k = 0; for (let y = 3; y < H - 3; y += 2) if (amber(x, y)) k++; wall[x] = k > 25 }
    for (let x = 45; x < 370; x++) if (wall[x]) {
      let e = x
      while (wall[e + 1]) e++
      const mid = (x + e) >> 1
      let lo = 2, hi = H - 3, best = 0, s = -1
      for (let y = 2; y <= H - 2; y++) {
        const open = y < H - 2 && !amber(mid, y)
        if (open && s < 0) s = y
        if (!open && s >= 0) { if (y - s > best) { best = y - s; lo = s; hi = y } s = -1 }
      }
      if (e - x >= 3) gates.push({x: mid, lo, hi, c: (lo + hi) / 2})
      x = e
    }
    return {p: n > 8 ? {x: sx / n, y: sy / n} : null, gates}
  }
  // Crossings 1 and 2: wait beside each gate, go when lined up with the gap.
  function crossing() {
    const h = []
    return {
      frame(f) {
        const q = seeGates(f)
        if (!q.p && h.length) q.p = h.at(-1).p
        h.push({t: f.raw, ...q})
        if (h.length > 12) h.shift()
      },
      input(P) {
        const a = h.at(-1)
        if (!a || !a.p) return {x: -30, y: -30, down: false}
        const lead = performance.now() - P.at + P.rtt, b = h[Math.max(0, h.length - 4)], dt = a.t - b.t || 1
        const px = a.p.x + (a.p.x - b.p.x) / dt * lead * .8, py = a.p.y + (a.p.y - b.p.y) / dt * lead * .8
        const g = a.gates.find(g => g.x + 13 > px)
        if (!g) return {x: 388, y: 115, down: true}
        const old = b.gates.find(k => Math.abs(k.x - g.x) < 4) || g, vy = (g.c - old.c) / dt
        const gap = ms => Math.max(42, Math.min(188, g.c + vy * ms))
        const go = px > g.x - 14 || Math.abs(gap(lead) - py) < 16
        return go ? {x: g.x + 28, y: gap(lead + 150), down: true} : {x: g.x - 24, y: gap(lead + 200), down: true}
      },
    }
  }
  // Least-squares sine fit, scanning the period.
  function fitSine(ts, cs) {
    let best = {e: Infinity}
    const t0 = ts[0]
    for (let T = 1800; T <= 9000; T *= 1.006) {
      const w = 2 * Math.PI / T, M = [0, 1, 2].map(() => [0, 0, 0, 0])
      const basis = t => [1, Math.cos(w * (t - t0)), Math.sin(w * (t - t0))]
      ts.forEach((t, i) => { const b = basis(t); for (let r = 0; r < 3; r++) { for (let c = 0; c < 3; c++) M[r][c] += b[r] * b[c]; M[r][3] += b[r] * cs[i] } })
      for (let r = 0; r < 3; r++) {
        const pv = M[r][r] || 1e-9
        for (let c = r; c < 4; c++) M[r][c] /= pv
        for (let q = 0; q < 3; q++) if (q !== r) { const k = M[q][r]; for (let c = r; c < 4; c++) M[q][c] -= k * M[r][c] }
      }
      const p = M.map(r => r[3]), at = t => basis(t).reduce((s, b, i) => s + b * p[i], 0)
      const e = ts.reduce((s, t, i) => s + (at(t) - cs[i]) ** 2, Math.hypot(p[1], p[2]) > 95 ? 1e6 : 0)
      if (e < best.e) best = {e, at}
    }
    return best.at
  }
  // Pick a height and time for each gate so that leader and followers all fit,
  // maximising the smallest clearance along the way.
  function planRoute(gates, x, y, t0, tail, tEnd) {
    const V = .088, DT = 60, Z = 12, NT = Math.floor((tEnd - t0) / DT), n = gates.length
    const YS = Array.from({length: 35}, (_, i) => 30 + 5 * i), NY = YS.length, clear = 2 * Z + tail
    if (!n) return [{t: t0, x, y}, {t: t0 + Math.hypot(386 - x, 115 - y) / V, x: 386, y: 115}]
    const room = gates.map(g => YS.map(v => Float32Array.from({length: NT + 40}, (_, k) => g.half - Math.abs(v - g.at(t0 + k * DT)))))
    const worst = (i, j, a, b) => { let m = 1e9; for (let k = Math.floor(a); k <= Math.ceil(b); k++) m = Math.min(m, room[i][j][Math.min(k, NT + 39)]); return m }
    const S = gates.map(() => ({m: new Float32Array(NT * NY).fill(-1e9), from: new Int32Array(NT * NY).fill(-1)}))
    for (let j = 0; j < NY; j++) for (let k = Math.ceil(Math.hypot(gates[0].x - Z - x, YS[j] - y) / V / DT); k < NT; k++) S[0].m[k * NY + j] = 60
    for (let i = 0; i < n - 1; i++) for (let k = 0; k < NT; k++) for (let j = 0; j < NY; j++) {
      const m0 = S[i].m[k * NY + j]
      if (m0 < 8) continue
      const through = worst(i, j, k, k + clear / V / DT)
      for (let q = 0; q < NY; q++) {
        const L = 2 * Z + Math.hypot(Math.max(0, gates[i + 1].x - gates[i].x - 2 * Z), YS[q] - YS[j])
        const k1 = k + Math.ceil(L / V / DT)
        for (let w = 0; w < 40 && k1 + w < NT; w++) {
          const m = Math.min(m0, L < clear ? worst(i, j, k, k + clear / V / DT + w) : through)
          if (m < 8) break
          const id = (k1 + w) * NY + q, score = m - w * .02
          if (score > S[i + 1].m[id]) { S[i + 1].m[id] = score; S[i + 1].from[id] = k * NY + j }
        }
      }
    }
    let top = -1e9, id = -1
    for (let k = 0; k < NT - 30; k++) for (let j = 0; j < NY; j++) {
      const m0 = S[n - 1].m[k * NY + j]
      if (m0 < 8) continue
      const m = Math.min(m0, worst(n - 1, j, k, k + clear / V / DT)) - k * .008
      if (m > top) { top = m; id = k * NY + j }
    }
    if (id < 0) return null
    const stops = []
    for (let i = n - 1; i >= 0; i--) { stops.unshift({x: gates[i].x, y: YS[id % NY], t: t0 + Math.floor(id / NY) * DT}); id = S[i].from[id] }
    const path = [{t: t0, x, y}]
    const walk = (X, Y, wait) => {
      const a = path.at(-1), t = a.t + Math.hypot(X - a.x, Y - a.y) / V
      path.push({t, x: X, y: Y})
      if (wait > t) path.push({t: wait, x: X, y: Y})
    }
    for (const s of stops) { walk(s.x - Z, s.y, s.t); walk(s.x + Z, s.y) }
    walk(388, 115)
    path.margin = top
    return path
  }
  function along(path, t) {
    if (t <= path[0].t) return path[0]
    for (let i = 1; i < path.length; i++) if (t <= path[i].t) {
      const a = path[i - 1], b = path[i], r = (t - a.t) / (b.t - a.t || 1)
      return {x: a.x + (b.x - a.x) * r, y: a.y + (b.y - a.y) * r}
    }
    return path.at(-1)
  }
  // Crossing 3: watch for five seconds, model every gate, then walk one planned route.
  function plannedCrossing() {
    const h = []
    let path = null, ready = null, off = 0
    return {
      frame(f) {
        const q = seeGates(f)
        h.push({t: f.raw, ...q})
        ready ??= f.raw + 5200
        if (path) {
          const w = along(path, f.raw)
          off = q.p && Math.hypot(q.p.x - w.x, q.p.y - w.y) > 30 ? off + 1 : 0
          if (off >= 4) { say('hit, replanning'); path = null; off = 0; ready = f.raw + 1300 }
        } else if (f.raw >= ready && q.p) {
          const n = h.map(k => k.gates.length).sort((a, b) => b - a)[h.length >> 2]
          const u = h.filter(k => k.gates.length === n)
          const gates = u[0].gates.map((g, i) => ({x: g.x, half: (g.hi - g.lo) / 2,
            at: fitSine(u.map(k => k.t), u.map(k => k.gates[i].c))})).filter(g => g.x > q.p.x)
          path = planRoute(gates, q.p.x, q.p.y, f.raw + 1500, 32, -600)
          say(path ? 'route planned' : 'no route yet')
          if (!path) ready = f.raw + 500
        }
      },
      input(P) {
        if (!path) return {x: -30, y: -30, down: false}
        const t = P.serverNow() + 130, a = along(path, t)
        return {x: a.x, y: a.y, down: t >= path[0].t}
      },
    }
  }

  // ---- rounds 7-9: antennas ------------------------------------------------
  function seeAntenna({W, H, D}) {
    let sx = 0, sy = 0, n = 0, locks = 0
    const box = () => [1e9, -1, 1e9, -1, 0], amber = box(), mint = box()
    const add = (o, x, y) => { o[0] = Math.min(o[0], x); o[1] = Math.max(o[1], x); o[2] = Math.min(o[2], y); o[3] = Math.max(o[3], y); o[4]++ }
    for (let y = 16; y < H - 1; y++) for (let x = 2; x < W - 2; x++) {
      const i = 4 * (y * W + x), r = D[i], g = D[i + 1], b = D[i + 2]
      if (r > 220 && g > 210 && b > 170) { sx += x; sy += y; n++ }
      else if (r > 200 && g > 130 && g < 205 && b < 135) add(amber, x, y)
      else if (g > 210 && r < 185 && b > 150 && g > r + 50) add(mint, x, y)
    }
    const o = amber[4] > mint[4] ? amber : mint
    for (let s = 0; s < 5; s++) { const i = 4 * (8 * W + 80 + 73 * s); if (D[i + 1] > 200 && D[i] < 190) locks++; else break }
    return {p: n > 8 ? {x: sx / n + .5, y: sy / n + .5} : null, locks,
      ring: o[4] > 50 && o[1] - o[0] > 28 && o[3] - o[2] > 28 ? {x: (o[0] + o[1]) / 2, y: (o[2] + o[3]) / 2} : null}
  }
  const turn = (x, y, k) => { for (let i = ((k % 4) + 4) % 4; i > 0; i--) [x, y] = [-y, x]; return [x, y] }
  function antenna(third) {
    const SPEED = 1.65                                 // px per second per px of stick
    let p = null, pt = 0, first = null, t0 = null, base = null, k = null, locks = 0, ring = [], sent = []
    return {
      frame(f) {
        t0 ??= f.raw
        const q = seeAntenna(f)
        if (q.locks > locks) { locks = q.locks; say('lock ' + locks); ring = []; if (third && base !== null) k = (base + locks) % 4 }
        if (q.ring) {
          const a = ring.at(-1)
          if (a && Math.hypot(a.x - q.ring.x, a.y - q.ring.y) > 20) ring = []
          ring.push({t: f.raw, ...q.ring})
          if (ring.length > 5) ring.shift()
        }
        if (!q.p) return
        p = q.p; pt = f.raw; first ??= p
        const dx = p.x - first.x, dy = p.y - first.y
        if (base === null && f.raw - t0 > 1500 && Math.hypot(dx, dy) > 8) {
          base = k = ((Math.round(Math.atan2(dy, dx) / (Math.PI / 2)) % 4) + 4) % 4
          say('controls turned ' + 90 * k + ' degrees')
        }
      },
      input(P) {
        if (!P.last || !p) return idle
        const now = P.serverNow()
        if (k === null) return now - t0 < 1000 ? {x: 250, y: 115, down: true} : idle   // test push right
        if (!ring.length) return idle
        const r = ring.at(-1), o = ring[0]
        const vx = ring.length > 2 ? (r.x - o.x) / (r.t - o.t) : 0, vy = ring.length > 2 ? (r.y - o.y) / (r.t - o.t) : 0
        let {x, y} = p                                 // add commands still on the wire
        sent.forEach((c, i) => {
          const s = Math.max(c.t, pt), e = sent[i + 1] ? sent[i + 1].t : now
          if (e > s) { x += c.wx * SPEED * (e - s) / 1000; y += c.wy * SPEED * (e - s) / 1000 }
        })
        const lead = now - r.t + 100, ex = r.x + vx * lead - x, ey = r.y + vy * lead - y
        const gain = Math.min(1.5, 95 / (Math.hypot(ex, ey) || 1))
        let wx = ex * gain + vx * 1000 / SPEED, wy = ey * gain + vy * 1000 / SPEED
        const m = Math.hypot(wx, wy)
        if (m > 105) { wx *= 105 / m; wy *= 105 / m }
        let c = idle
        if (m > 4) { const [a, b] = turn(wx, wy, 4 - k); c = {x: 200 + a, y: 115 + b, down: true} } else wx = wy = 0
        sent.push({t: now, wx, wy})
        if (sent.length > 40) sent.shift()
        return c
      },
    }
  }

  // ---- runner --------------------------------------------------------------
  const wait = ms => new Promise(r => setTimeout(r, ms))
  async function next() {
    const button = () => document.querySelector('[data-go="track"]')
    if (!button()) return 'Open Shut down first.'
    const text = button().closest('article').innerText
    const bot = /Repeater \d of 3/.test(text) ? repeater
      : /Crossing 3 \/ 3/.test(text) ? plannedCrossing
      : /Crossing \d \/ 3/.test(text) ? crossing
      : () => antenna(/Antenna 3 \/ 3 ·/.test(text))
    for (let i = 0; i < 4; i++) {                      // the first click may only refresh state
      log.length = 0; pump = null; config = bot()
      button()?.click()
      for (let k = 0; k < 25 && !document.querySelector('#scope'); k++) await wait(150)
      if (document.querySelector('#scope')) {
        while (document.querySelector('#scope')) await wait(200)
        return log.at(-1)
      }
    }
    return 'Round did not start. Wait ten seconds and try again.'
  }
  window.deadAir = {next, log, _test: {predictLight, updateTracks, fitSine, planRoute, along}}
})()
