import { useEffect, useState } from 'react'
import type { Index, Quartier } from './types'
import { CarteDvf, CartePages } from './Cartes'
import { fmtDate } from './format'

async function charger<T>(chemin: string): Promise<T> {
  const r = await fetch(`./data/${chemin}`, { cache: 'no-cache' })
  if (!r.ok) throw new Error(`${chemin} : ${r.status}`)
  return r.json()
}

export default function App() {
  const [index, setIndex] = useState<Index | null>(null)
  const [actif, setActif] = useState<string | null>(() => localStorage.getItem('quartier'))
  const [quartier, setQuartier] = useState<Quartier | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)

  useEffect(() => { charger<Index>('index.json').then(setIndex).catch(e => setErreur(String(e))) }, [])

  const id = actif && index?.quartiers.some(q => q.id === actif) ? actif : index?.quartiers[0]?.id
  useEffect(() => {
    if (!id) return
    localStorage.setItem('quartier', id)
    setQuartier(null)
    charger<Quartier>(`${id}.json`).then(setQuartier).catch(e => setErreur(String(e)))
  }, [id])

  return (
    <div className="app">
      <header className="top">
        <h1>Veille quartier</h1>
        {index && <span className="maj">Mis à jour le {fmtDate(index.genere_le)}</span>}
      </header>
      {index?.demo && <div className="demo">Données de démonstration : le collecteur n'a pas encore tourné.</div>}
      <nav className="tabs" role="tablist">
        {index?.quartiers.map(q => (
          <button key={q.id} role="tab" aria-selected={q.id === id} onClick={() => setActif(q.id)}>{q.nom}</button>
        ))}
      </nav>
      <main>
        {erreur && <p className="muted">Impossible de charger les données ({erreur}).</p>}
        {!quartier && !erreur && <p className="muted">Chargement…</p>}
        {quartier?.sujets.map(s => s.type === 'dvf' ? <CarteDvf key={s.id} s={s} /> : <CartePages key={s.id} s={s} />)}
      </main>
    </div>
  )
}
