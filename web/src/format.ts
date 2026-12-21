const euros = new Intl.NumberFormat('fr-FR', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const nombre = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 0 })

export const fmtEuros = (v: number | null | undefined) => (v == null ? '—' : euros.format(v))
export const fmtM2 = (v: number | null | undefined) => (v == null ? '—' : `${nombre.format(v)} €/m²`)
export const fmtNombre = (v: number) => nombre.format(v)

export function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso.length === 10 ? iso + 'T12:00:00' : iso)
  return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** Date d'un document : jour complet, ou mois seul (« oct. 2026 ») si le jour est inconnu. */
export function fmtDateDoc(iso: string): string {
  if (iso.length === 7) return new Date(iso + '-15T12:00:00').toLocaleDateString('fr-FR', { month: 'short', year: 'numeric' })
  return fmtDate(iso)
}

export function fmtPeriode(p: string): string {
  const [annee, s] = p.split('-')
  return `${s === 'S1' ? '1er' : '2e'} sem. ${annee}`
}

/** Instant affiché à l'heure de Paris, par ex. « 21 déc., 20:15 ». */
export const fmtInstant = (t: number) =>
  new Date(t).toLocaleString('fr-FR', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'Europe/Paris' })

/** Pas « rond » (1, 2 ou 5 × 10ⁿ) qui donne environ cinq graduations. */
export function pasRond(etendue: number): number {
  const brut = etendue / 5, p = 10 ** Math.floor(Math.log10(brut))
  return [1, 2, 5, 10].map(m => m * p).find(v => v >= brut)!
}
