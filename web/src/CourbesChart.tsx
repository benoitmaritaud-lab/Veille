import { useState } from 'react'
import { fmtDate, fmtNombre } from './format'

const W = 360, H = 230, M = { t: 10, r: 10, b: 24, l: 36 }
const temps = (iso: string) => Date.parse(iso + 'T12:00:00Z')

/** Pas « rond » (1, 2 ou 5 × 10ⁿ) qui donne environ cinq graduations. */
function pasRond(etendue: number): number {
  const brut = etendue / 5, p = 10 ** Math.floor(Math.log10(brut))
  return [1, 2, 5, 10].map(m => m * p).find(v => v >= brut)!
}

/** Courbes de même unité sur un seul axe, zéro toujours visible. Toucher ou survoler pour lire les valeurs. */
export function CourbesChart({ titre, series, points, unite }: {
  titre: string; series: string[]; points: { date: string; valeurs: number[] }[]; unite: string
}) {
  const [survol, setSurvol] = useState<number | null>(null)
  const valeurs = points.flatMap(p => p.valeurs)
  const min = Math.min(0, ...valeurs), max = Math.max(0, ...valeurs)
  const pas = pasRond(max - min || 1)
  const kmin = Math.floor(min / pas), kmax = Math.max(Math.ceil(max / pas), kmin + 1)
  const graduations = Array.from({ length: kmax - kmin + 1 }, (_, i) => (kmin + i) * pas)

  const t0 = temps(points[0].date), t1 = temps(points[points.length - 1].date)
  const x = (t: number) => M.l + ((t - t0) / (t1 - t0)) * (W - M.l - M.r)
  const y = (v: number) => H - M.b - ((v - kmin * pas) / ((kmax - kmin) * pas)) * (H - M.t - M.b)
  const annees: number[] = []
  for (let a = Number(points[0].date.slice(0, 4)) + 1; temps(`${a}-01-01`) <= t1; a++) annees.push(a)

  const viser = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const t = t0 + ((((e.clientX - r.left) / r.width) * W - M.l) / (W - M.l - M.r)) * (t1 - t0)
    let i = 0
    points.forEach((p, k) => { if (Math.abs(temps(p.date) - t) < Math.abs(temps(points[i].date) - t)) i = k })
    setSurvol(i)
  }
  const deplacer = (e: React.KeyboardEvent) => {
    const d = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
    if (!d) return
    e.preventDefault()
    setSurvol(i => Math.min(points.length - 1, Math.max(0, (i ?? points.length) + d)))
  }

  const fin = points[points.length - 1].date
  const anniversaires = points.filter(p => p.date.slice(5) === fin.slice(5)
    || (fin.endsWith('02-29') && p.date.endsWith('02-28'))).reverse()
  const vu = survol == null ? null : points[survol]
  const xVu = vu ? x(temps(vu.date)) / W : 0

  return (
    <div className="chart">
      <div className="legend" aria-hidden="true">
        {series.map((nom, k) => <span key={nom}><i className={`swatch s${k + 1}`} />{nom}</span>)}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0} aria-label={`${titre}, en ${unite}. Chiffres dans le tableau ci-dessous.`}
        onPointerMove={viser} onPointerDown={viser} onKeyDown={deplacer} onBlur={() => setSurvol(null)}
        onPointerLeave={e => { if (e.pointerType === 'mouse') setSurvol(null) }}>
        {graduations.map(g => (
          <g key={g}>
            <line className={g === 0 ? 'zero' : 'grid'} x1={M.l} x2={W - M.r} y1={y(g)} y2={y(g)} />
            <text className="axis" x={M.l - 6} y={y(g) + 4} textAnchor="end">{fmtNombre(g)}</text>
          </g>
        ))}
        {annees.map(a => (
          <text key={a} className="axis" x={x(temps(`${a}-01-01`))} y={H - 8} textAnchor="middle">{a}</text>
        ))}
        {vu && <line className="crosshair" x1={xVu * W} x2={xVu * W} y1={M.t} y2={H - M.b} />}
        {series.map((nom, k) => (
          <g key={nom} className={`s${k + 1}`}>
            <path className="line" d={points.map((p, i) => `${i ? 'L' : 'M'}${x(temps(p.date)).toFixed(1)},${y(p.valeurs[k]).toFixed(1)}`).join('')} />
            {vu && <circle className="dot" cx={xVu * W} cy={y(vu.valeurs[k])} r={5} />}
          </g>
        ))}
      </svg>
      {vu && (
        <div className="tooltip" style={{ top: '30%', left: `${xVu * 100}%`, transform: `translateX(-${xVu * 100}%)` }}>
          <strong>{fmtDate(vu.date)}</strong>
          {series.map((nom, k) => <div key={nom}><i className={`swatch s${k + 1}`} />{nom} : {fmtNombre(vu.valeurs[k])} {unite}</div>)}
        </div>
      )}
      <details className="table-view">
        <summary>Voir les chiffres</summary>
        <table>
          <thead><tr><th>Date</th>{series.map(nom => <th key={nom}>{nom} ({unite})</th>)}</tr></thead>
          <tbody>
            {anniversaires.map(p => (
              <tr key={p.date}><td>{fmtDate(p.date)}</td>{p.valeurs.map((v, k) => <td key={series[k]}>{fmtNombre(v)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
