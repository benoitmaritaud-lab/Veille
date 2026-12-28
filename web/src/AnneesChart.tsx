import { useState } from 'react'
import { fmtNombre, pasRond } from './format'

const W = 360, H = 240, M = { t: 10, r: 10, b: 24, l: 46 }
const MAX = 8  // au-delà, les couleurs ne se distinguent plus
const JOUR = 86400000
// Calendrier commun de 366 jours : le 29 février reste vide les années non bissextiles.
const REF = Date.UTC(2024, 0, 1)
const MOIS = Array.from({ length: 12 }, (_, m) => ({
  debut: (Date.UTC(2024, m, 1) - REF) / JOUR, fin: (Date.UTC(2024, m + 1, 1) - REF) / JOUR,
  court: 'JFMAMJJASOND'[m],
  nom: new Date(Date.UTC(2024, m, 1)).toLocaleDateString('fr-FR', { month: 'long', timeZone: 'UTC' }),
}))
const jourDe = (i: number) => new Date(REF + i * JOUR).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', timeZone: 'UTC' })

function surCalendrierCommun(annee: number, valeurs: (number | null)[]): (number | null)[] {
  const bissextile = new Date(Date.UTC(annee, 1, 29)).getUTCMonth() === 1
  return bissextile || valeurs.length < 60 ? valeurs : [...valeurs.slice(0, 59), null, ...valeurs.slice(59)]
}

const moyenne = (v: (number | null | undefined)[]) => {
  const connus = v.filter(x => x != null)
  return connus.length ? connus.reduce((a, b) => a + b, 0) / connus.length : null
}

/** Une courbe par année choisie, de janvier à décembre. Une année garde sa couleur tant qu'elle est affichée. */
export function AnneesChart({ titre, annees, unite }: { titre: string; annees: Record<string, (number | null)[]>; unite: string }) {
  const toutes = Object.keys(annees).map(Number).sort((a, b) => b - a)
  const [places, setPlaces] = useState<(number | null)[]>(() => Array.from({ length: MAX }, (_, i) => (i < 2 ? toutes[i] ?? null : null)))
  const [survol, setSurvol] = useState<number | null>(null)

  const choisies = places.flatMap((a, i) => a != null && annees[a] ? [{ annee: a, cls: `s${i + 1}`, v: surCalendrierCommun(a, annees[a]) }] : [])
    .sort((a, b) => b.annee - a.annee)
  const complet = choisies.length >= MAX
  const basculer = (a: number) => setPlaces(p => {
    if (p.includes(a)) return p.map(x => (x === a ? null : x))
    const libre = p.indexOf(null)
    return libre < 0 ? p : p.map((x, i) => (i === libre ? a : x))
  })

  const valeurs = choisies.flatMap(c => c.v.filter(x => x != null))
  const min = valeurs.length ? Math.min(...valeurs) : 0, max = valeurs.length ? Math.max(...valeurs) : 1
  const pas = pasRond(max - min || 1)
  const kmin = Math.floor(min / pas), kmax = Math.max(Math.ceil(max / pas), kmin + 1)
  const graduations = Array.from({ length: kmax - kmin + 1 }, (_, i) => (kmin + i) * pas)
  const x = (i: number) => M.l + (i / 365) * (W - M.l - M.r)
  const y = (v: number) => H - M.b - ((v - kmin * pas) / ((kmax - kmin) * pas)) * (H - M.t - M.b)

  const viser = (e: React.PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const part = (((e.clientX - r.left) / r.width) * W - M.l) / (W - M.l - M.r)
    setSurvol(Math.min(365, Math.max(0, Math.round(part * 365))))
  }
  const deplacer = (e: React.KeyboardEvent) => {
    const d = e.key === 'ArrowLeft' ? -1 : e.key === 'ArrowRight' ? 1 : 0
    if (!d) return
    e.preventDefault()
    setSurvol(i => Math.min(365, Math.max(0, (i ?? 366) + d)))
  }
  const pVu = survol == null ? 0 : (x(survol) / W) * 100

  return (
    <div className="chart">
      <div className="annees" role="group" aria-label="Années affichées">
        {toutes.map(a => {
          const place = places.indexOf(a)
          return (
            <button key={a} aria-pressed={place >= 0} disabled={place < 0 && complet} onClick={() => basculer(a)}>
              {place >= 0 && <i className={`swatch s${place + 1}`} />}{a}
            </button>
          )
        })}
      </div>
      {complet && <p className="muted">{MAX} années au maximum : retires-en une pour en ajouter une autre.</p>}
      {choisies.length === 0 ? <p className="muted">Choisis au moins une année.</p> : <>
        <div className="legend" aria-hidden="true">Moyenne du jour, en {unite}</div>
        <div className="trace">
          <svg viewBox={`0 0 ${W} ${H}`} role="img" tabIndex={0}
            aria-label={`${titre}, en ${unite} : ${choisies.map(c => c.annee).join(', ')}. Moyennes par mois dans le tableau ci-dessous.`}
            onPointerMove={viser} onPointerDown={viser} onKeyDown={deplacer} onBlur={() => setSurvol(null)}
            onPointerLeave={e => { if (e.pointerType === 'mouse') setSurvol(null) }}>
            {graduations.map(g => (
              <g key={g}>
                <line className={g === 0 ? 'zero' : 'grid'} x1={M.l} x2={W - M.r} y1={y(g)} y2={y(g)} />
                <text className="axis" x={M.l - 6} y={y(g) + 4} textAnchor="end">{fmtNombre(g)}</text>
              </g>
            ))}
            {MOIS.map(m => <text key={m.debut} className="axis" x={x((m.debut + m.fin) / 2)} y={H - 8} textAnchor="middle">{m.court}</text>)}
            {survol != null && <line className="crosshair" x1={x(survol)} x2={x(survol)} y1={M.t} y2={H - M.b} />}
            {[...choisies].reverse().map(c => {
              const pts = c.v.flatMap((v, i) => (v == null ? [] : [`${x(i).toFixed(1)},${y(v).toFixed(1)}`]))
              const vu = survol == null ? null : c.v[survol]
              return (
                <g key={c.annee} className={c.cls}>
                  <path className="line annee" d={`M${pts.join('L')}`} />
                  {vu != null && <circle className="dot" cx={x(survol!)} cy={y(vu)} r={4} />}
                </g>
              )
            })}
          </svg>
          {survol != null && (
            <div className="tooltip" style={{ top: 0, transform: 'none', ...(pVu > 55 ? { right: `${103 - pVu}%` } : { left: `${pVu + 3}%` }) }}>
              <strong>{jourDe(survol)}</strong>
              {choisies.map(c => (
                <div key={c.annee}><i className={`swatch ${c.cls}`} />{c.annee} : {c.v[survol] == null ? '—' : `${fmtNombre(c.v[survol]!)} ${unite}`}</div>
              ))}
            </div>
          )}
        </div>
        <details className="table-view">
          <summary>Voir les moyennes par mois</summary>
          <div className="defile">
            <table>
              <thead><tr><th>{unite}</th>{choisies.map(c => <th key={c.annee}>{c.annee}</th>)}</tr></thead>
              <tbody>
                {MOIS.map(m => (
                  <tr key={m.debut}><td>{m.nom}</td>
                    {choisies.map(c => { const v = moyenne(c.v.slice(m.debut, m.fin)); return <td key={c.annee}>{v == null ? '—' : fmtNombre(v)}</td> })}
                  </tr>
                ))}
                <tr><th>Année</th>{choisies.map(c => <th key={c.annee}>{fmtNombre(moyenne(c.v) ?? 0)}</th>)}</tr>
              </tbody>
            </table>
          </div>
        </details>
      </>}
    </div>
  )
}
