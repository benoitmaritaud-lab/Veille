import { useState } from 'react'
import type { StatType, TypeLogement } from './types'
import { fmtM2, fmtPeriode } from './format'

const SERIES: { type: TypeLogement; label: string; cls: string }[] = [
  { type: 'Appartement', label: 'Appartements', cls: 's1' },
  { type: 'Maison', label: 'Maisons', cls: 's2' },
]

const W = 360, H = 200, M = { t: 10, r: 10, b: 24, l: 44 }

/** Médiane du prix au m² par semestre : une ligne par type de logement, une seule échelle. */
export function PrixChart({ stats }: { stats: Record<TypeLogement, StatType> }) {
  const [survol, setSurvol] = useState<number | null>(null)
  const periodes = [...new Set(SERIES.flatMap(s => stats[s.type]?.par_semestre.map(p => p.periode) ?? []))].sort()
  const valeurs = SERIES.flatMap(s => stats[s.type]?.par_semestre.map(p => p.mediane_m2 ?? NaN) ?? []).filter(Number.isFinite)
  if (periodes.length < 2 || valeurs.length === 0) return <p className="muted">Pas assez de ventes pour tracer une évolution.</p>

  const pas = 1000
  const ymin = Math.floor(Math.min(...valeurs) / pas) * pas
  const ymax = Math.ceil(Math.max(...valeurs) / pas) * pas || pas
  const x = (i: number) => M.l + (i * (W - M.l - M.r)) / (periodes.length - 1)
  const y = (v: number) => H - M.b - ((v - ymin) / (ymax - ymin || 1)) * (H - M.t - M.b)
  const graduations = Array.from({ length: Math.round((ymax - ymin) / pas) + 1 }, (_, i) => ymin + i * pas)
  const tous = graduations.length > 5 ? graduations.filter((_, i) => i % 2 === 0) : graduations

  const points = (t: TypeLogement) => {
    const parP = new Map(stats[t]?.par_semestre.map(p => [p.periode, p]) ?? [])
    return periodes.map((p, i) => ({ i, p: parP.get(p) })).filter(d => d.p?.mediane_m2 != null)
  }

  return (
    <div className="chart">
      <div className="legend" aria-hidden="true">
        {SERIES.filter(s => stats[s.type]?.nombre).map(s => (
          <span key={s.type}><i className={`swatch ${s.cls}`} />{s.label}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Évolution de la médiane du prix au m² par semestre"
        onMouseLeave={() => setSurvol(null)}>
        {tous.map(g => (
          <g key={g}>
            <line className="grid" x1={M.l} x2={W - M.r} y1={y(g)} y2={y(g)} />
            <text className="axis" x={M.l - 8} y={y(g) + 4} textAnchor="end">{(g / 1000).toLocaleString('fr-FR')} k€</text>
          </g>
        ))}
        {periodes.map((p, i) => (i % Math.ceil(periodes.length / 4) === 0 || i === periodes.length - 1) && (
          <text key={p} className="axis" x={x(i)} y={H - 8} textAnchor={i === periodes.length - 1 ? "end" : i === 0 ? "start" : "middle"}>{p.slice(0, 4)}</text>
        ))}
        {survol != null && <line className="crosshair" x1={x(survol)} x2={x(survol)} y1={M.t} y2={H - M.b} />}
        {SERIES.map(s => {
          const pts = points(s.type)
          if (!pts.length) return null
          return (
            <g key={s.type} className={s.cls}>
              <path className="line" d={pts.map((d, k) => `${k ? 'L' : 'M'}${x(d.i)},${y(d.p!.mediane_m2!)}`).join('')} />
              {pts.filter(d => d.i === survol).map(d => <circle key={d.i} className="dot" cx={x(d.i)} cy={y(d.p!.mediane_m2!)} r={5} />)}
            </g>
          )
        })}
        {periodes.map((p, i) => (
          <rect key={p} x={x(i) - (W - M.l - M.r) / (periodes.length - 1) / 2} y={0}
            width={(W - M.l - M.r) / (periodes.length - 1)} height={H} fill="transparent"
            onMouseEnter={() => setSurvol(i)} onTouchStart={() => setSurvol(i)} />
        ))}
      </svg>
      {survol != null && (
        <div className="tooltip" style={{ left: `${(x(survol) / W) * 100}%` }}>
          <strong>{fmtPeriode(periodes[survol])}</strong>
          {SERIES.map(s => {
            const p = stats[s.type]?.par_semestre.find(q => q.periode === periodes[survol])
            return p ? <div key={s.type}><i className={`swatch ${s.cls}`} />{s.label} : {fmtM2(p.mediane_m2)} ({p.nombre} ventes)</div> : null
          })}
        </div>
      )}
      <details className="table-view">
        <summary>Voir les chiffres</summary>
        <table>
          <thead><tr><th>Semestre</th>{SERIES.map(s => <th key={s.type}>{s.label}</th>)}</tr></thead>
          <tbody>
            {[...periodes].reverse().map(p => (
              <tr key={p}><td>{fmtPeriode(p)}</td>
                {SERIES.map(s => {
                  const q = stats[s.type]?.par_semestre.find(r => r.periode === p)
                  return <td key={s.type}>{q ? `${fmtM2(q.mediane_m2)} (${q.nombre})` : '—'}</td>
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
