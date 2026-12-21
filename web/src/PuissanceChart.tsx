import { useState } from 'react'
import { fmtInstant, fmtNombre, pasRond } from './format'

export interface Releve { t: number; v: number | null }

const W = 360, H = 230, M = { t: 10, r: 10, b: 24, l: 46 }
const JOUR = 86400000
const PERIODES = [{ nom: '1 mois', jours: Infinity }, { nom: '7 jours', jours: 7 }, { nom: '24 h', jours: 1 }]
const PARIS = 'Europe/Paris'
const jourDe = (t: number) => new Date(t).toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', timeZone: PARIS })
const heureDe = (t: number) => Number(new Date(t).toLocaleString('en-GB', { hour: '2-digit', hourCycle: 'h23', timeZone: PARIS }))

/** Puissance à pas fin, avec le zéro comme repère et un choix de période pour distinguer chaque relevé. */
export function PuissanceChart({ titre, releves, unite }: { titre: string; releves: Releve[]; unite: string }) {
  const [periode, setPeriode] = useState(0)
  const [survol, setSurvol] = useState<number | null>(null)
  const t1 = releves[releves.length - 1].t
  const vus = releves.filter(r => r.t >= t1 - PERIODES[periode].jours * JOUR)
  const t0 = vus[0].t
  const valeurs = vus.flatMap(r => r.v == null ? [] : [r.v])
  const min = Math.min(0, ...valeurs), max = Math.max(0, ...valeurs)
  const pas = pasRond(max - min || 1)
  const kmin = Math.floor(min / pas), kmax = Math.max(Math.ceil(max / pas), kmin + 1)
  const graduations = Array.from({ length: kmax - kmin + 1 }, (_, i) => (kmin + i) * pas)
  const x = (t: number) => M.l + ((t - t0) / (t1 - t0 || 1)) * (W - M.l - M.r)
  const y = (v: number) => H - M.b - ((v - kmin * pas) / ((kmax - kmin) * pas)) * (H - M.t - M.b)

  // Repères de temps à l'heure de Paris : toutes les 6 h sur un jour, sinon à minuit.
  const court = PERIODES[periode].jours === 1
  const heuresPleines = vus.filter(r => r.t % 3600000 === 0 && (court ? heureDe(r.t) % 6 === 0 : heureDe(r.t) === 0))
  const saut = Math.ceil(heuresPleines.length / 5)
  const reperes = heuresPleines.filter((_, i) => i % saut === 0).filter(r => x(r.t) > M.l + 12 && x(r.t) < W - M.r - 12)

  // Une portion par suite de relevés sans trou.
  const portions: { t: number; v: number }[][] = [[]]
  vus.forEach(r => { if (r.v == null) portions.push([]); else portions[portions.length - 1].push({ t: r.t, v: r.v }) })
  const traces = portions.filter(p => p.length > 0).map(p => ({
    debut: p[0].t, ligne: p.map((r, i) => `${i ? 'L' : 'M'}${x(r.t).toFixed(2)},${y(r.v).toFixed(1)}`).join(''), fin: p[p.length - 1].t,
  }))

  const viser = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const p = (((e.clientX - r.left) / r.width) * W - M.l) / (W - M.l - M.r)
    setSurvol(Math.min(vus.length - 1, Math.max(0, Math.round(p * (vus.length - 1)))))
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
  releves.forEach(r => {
    if (r.v == null) return
    const j = jourDe(r.t)
    jours.set(j, [...(jours.get(j) ?? []), r.v])
  })

  return (
    <div className="chart">
      <div className="periodes" role="group" aria-label="Période affichée">
        {PERIODES.map((p, i) => (
          <button key={p.nom} aria-pressed={i === periode} onClick={() => { setPeriode(i); setSurvol(null) }}>{p.nom}</button>
        ))}
      </div>
      <div className="legend" aria-hidden="true">En {unite}, heure de Paris</div>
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
          {traces.map(p => (
            <g key={p.debut}>
              <path className="aire" d={`${p.ligne}L${x(p.fin).toFixed(2)},${y(0)}L${x(p.debut).toFixed(2)},${y(0)}Z`} />
              <path className={periode === 0 ? 'line fine' : 'line'} d={p.ligne} />
            </g>
          ))}
          {vu && <line className="crosshair" x1={x(vu.t)} x2={x(vu.t)} y1={M.t} y2={H - M.b} />}
          {vu?.v != null && <circle className="dot" cx={x(vu.t)} cy={y(vu.v)} r={5} />}
        </g>
      </svg>
      {vu && (
        <div className="tooltip" style={{ top: 36, left: `${pVu}%`, transform: `translateX(-${pVu}%)` }}>
          <strong>{fmtInstant(vu.t)}</strong>
          <div>{vu.v == null ? 'Relevé manquant' : `${fmtNombre(vu.v)} ${unite}`}</div>
        </div>
      )}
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
