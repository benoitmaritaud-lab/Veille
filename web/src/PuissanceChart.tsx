import { useState } from 'react'
import { Tuile } from './Tuile'
import { fmtInstant, fmtNombre, pasRond } from './format'

export interface Releve { t: number; v: number | null }

const W = 360, H = 230, M = { t: 10, r: 10, b: 24, l: 46 }
const JOUR = 86400000
type Periode = { nom: string; mois?: number; jours?: number }
const PERIODES: Periode[] = [{ nom: '2 mois', mois: 2 }, { nom: '1 mois', mois: 1 }, { nom: '7 jours', jours: 7 }, { nom: '24 h', jours: 1 }]
const PARIS = 'Europe/Paris'
const fmtJour = new Intl.DateTimeFormat('fr-FR', { day: 'numeric', month: 'short', timeZone: PARIS })
const fmtHeure = new Intl.DateTimeFormat('en-GB', { hour: '2-digit', hourCycle: 'h23', timeZone: PARIS })
const fmtIso = new Intl.DateTimeFormat('sv-SE', { timeZone: PARIS })
const jourDe = (t: number) => fmtJour.format(t)
const heureDe = (t: number) => Number(fmtHeure.format(t))

/** Décale d'une période (sens -1 ou +1) ; un mois plus court s'arrête à son dernier jour. */
function decaler(t: number, p: Periode, sens: number): number {
  if (p.jours) return t + sens * p.jours * JOUR
  const d = new Date(t), jour = d.getUTCDate()
  d.setUTCDate(1)
  d.setUTCMonth(d.getUTCMonth() + sens * p.mois!)
  d.setUTCDate(Math.min(jour, new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 0)).getUTCDate()))
  return d.getTime()
}

/** Minuit, heure de Paris, à la fin du jour choisi (AAAA-MM-JJ). */
function finDuJour(iso: string): number {
  const t = Date.parse(iso + 'T00:00:00Z') + JOUR
  return heureDe(t - 3600000) === 0 ? t - 3600000 : t - 7200000
}

/** Puissance à pas fin, avec le zéro comme repère et un choix de période pour distinguer chaque relevé. */
export function PuissanceChart({ titre, releves, unite }: { titre: string; releves: Releve[]; unite: string }) {
  const [periode, setPeriode] = useState(1)
  const [finChoisie, setFinChoisie] = useState<number | null>(null)  // null : dernier relevé
  const [survol, setSurvol] = useState<number | null>(null)
  const p = PERIODES[periode]
  const premier = releves[0].t, dernier = releves[releves.length - 1].t
  const finMin = Math.min(dernier, decaler(premier, p, 1))
  const t1 = Math.max(finMin, Math.min(dernier, finChoisie ?? dernier))
  const t0 = Math.max(premier, decaler(t1, p, -1))
  const vus = releves.filter(r => r.t >= t0 && r.t <= t1)
  const aller = (t: number) => { setFinChoisie(t >= dernier ? null : t); setSurvol(null) }
  const valeurs = vus.flatMap(r => r.v == null ? [] : [r.v])
  const min = Math.min(0, ...valeurs), max = Math.max(0, ...valeurs)
  const pas = pasRond(max - min || 1)
  const kmin = Math.floor(min / pas), kmax = Math.max(Math.ceil(max / pas), kmin + 1)
  const graduations = Array.from({ length: kmax - kmin + 1 }, (_, i) => (kmin + i) * pas)
  const x = (t: number) => M.l + ((t - t0) / (t1 - t0 || 1)) * (W - M.l - M.r)
  const y = (v: number) => H - M.b - ((v - kmin * pas) / ((kmax - kmin) * pas)) * (H - M.t - M.b)

  // Repères de temps à l'heure de Paris : toutes les 6 h sur un jour, sinon à minuit.
  const court = p.jours === 1
  const heuresPleines = vus.filter(r => r.t % 3600000 === 0 && (court ? heureDe(r.t) % 6 === 0 : heureDe(r.t) === 0))
  const saut = Math.ceil(heuresPleines.length / 5)
  const reperes = heuresPleines.filter((_, i) => i % saut === 0).filter(r => x(r.t) > M.l + 12 && x(r.t) < W - M.r - 12)

  // Une portion par suite de relevés sans trou.
  const portions: { t: number; v: number }[][] = [[]]
  vus.forEach(r => { if (r.v == null) portions.push([]); else portions[portions.length - 1].push({ t: r.t, v: r.v }) })
  const traces = portions.filter(q => q.length > 0).map(q => ({
    debut: q[0].t, ligne: q.map((r, i) => `${i ? 'L' : 'M'}${x(r.t).toFixed(2)},${y(r.v).toFixed(1)}`).join(''), fin: q[q.length - 1].t,
  }))

  const viser = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const part = (((e.clientX - r.left) / r.width) * W - M.l) / (W - M.l - M.r)
    setSurvol(Math.min(vus.length - 1, Math.max(0, Math.round(part * (vus.length - 1)))))
  }
  const deplacer = (e: React.KeyboardEvent) => {
    const d = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
    if (!d) return
    e.preventDefault()
    setSurvol(i => Math.min(vus.length - 1, Math.max(0, (i ?? vus.length) + d)))
  }
  const vu = survol == null ? null : vus[survol]
  const pVu = vu ? (x(vu.t) / W) * 100 : 0

  const jours = new Map<string, number[]>()
  vus.forEach(r => {
    if (r.v == null) return
    const j = jourDe(r.t), v = jours.get(j)
    if (v) v.push(r.v); else jours.set(j, [r.v])
  })

  return (
    <div className="chart">
      <div className="periodes" role="group" aria-label="Période affichée">
        {PERIODES.map((q, i) => (
          <button key={q.nom} aria-pressed={i === periode} onClick={() => { setPeriode(i); setSurvol(null) }}>{q.nom}</button>
        ))}
      </div>
      <div className="navigation">
        <button aria-label="Période précédente" disabled={t1 <= finMin} onClick={() => aller(decaler(t1, p, -1))}>‹</button>
        <label>Jusqu'au
          <input type="date" value={fmtIso.format(t1 - 1)} min={fmtIso.format(finMin)} max={fmtIso.format(dernier)}
            onChange={e => { if (e.target.value) aller(finDuJour(e.target.value)) }} />
        </label>
        <button aria-label="Période suivante" disabled={t1 >= dernier} onClick={() => aller(decaler(t1, p, 1))}>›</button>
      </div>
      {valeurs.length > 0 && (
        <div className="tiles deux">
          <Tuile label="Moyenne de la période" valeur={`${fmtNombre(valeurs.reduce((a, b) => a + b, 0) / valeurs.length)} ${unite}`} />
          <Tuile label="Temps au-dessus de zéro" valeur={`${Math.round((100 * valeurs.filter(v => v > 0).length) / valeurs.length)} %`} />
        </div>
      )}
      <div className="legend" aria-hidden="true">En {unite}, heure de Paris</div>
      <div className="trace">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0} aria-label={`${titre}, en ${unite}. Moyennes par jour dans le tableau ci-dessous.`}
        onPointerMove={viser} onPointerDown={viser} onKeyDown={deplacer} onBlur={() => setSurvol(null)}
        onPointerLeave={e => { if (e.pointerType === 'mouse') setSurvol(null) }}>
        {graduations.map(g => (
          <g key={g}>
            <line className={g === 0 ? 'zero' : 'grid'} x1={M.l} x2={W - M.r} y1={y(g)} y2={y(g)} />
            <text className="axis" x={M.l - 6} y={y(g) + 4} textAnchor="end">{fmtNombre(g)}</text>
          </g>
        ))}
        {reperes.map(r => (
          <text key={r.t} className="axis" x={x(r.t)} y={H - 8} textAnchor="middle">{court ? `${heureDe(r.t)} h` : jourDe(r.t)}</text>
        ))}
        <g className="s1">
          {traces.map(q => (
            <g key={q.debut}>
              <path className="aire" d={`${q.ligne}L${x(q.fin).toFixed(2)},${y(0)}L${x(q.debut).toFixed(2)},${y(0)}Z`} />
              <path className={p.mois ? 'line fine' : 'line'} d={q.ligne} />
            </g>
          ))}
          {vu && <line className="crosshair" x1={x(vu.t)} x2={x(vu.t)} y1={M.t} y2={H - M.b} />}
          {vu?.v != null && <circle className="dot" cx={x(vu.t)} cy={y(vu.v)} r={5} />}
        </g>
      </svg>
      {vu && (
        <div className="tooltip" style={{ top: 0, left: `${pVu}%`, transform: `translateX(-${pVu}%)` }}>
          <strong>{fmtInstant(vu.t)}</strong>
          <div>{vu.v == null ? 'Relevé manquant' : `${fmtNombre(vu.v)} ${unite}`}</div>
        </div>
      )}
      </div>
      <details className="table-view">
        <summary>Voir les chiffres par jour</summary>
        <table>
          <thead><tr><th>Jour</th><th>Moyenne ({unite})</th><th>Min.</th><th>Max.</th></tr></thead>
          <tbody>
            {[...jours].reverse().map(([j, v]) => (
              <tr key={j}><td>{j}</td><td>{fmtNombre(v.reduce((a, b) => a + b, 0) / v.length)}</td><td>{fmtNombre(Math.min(...v))}</td><td>{fmtNombre(Math.max(...v))}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
