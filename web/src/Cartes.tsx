import { useState } from 'react'
import type { SujetAnnees, SujetCourbes, SujetDvf, SujetPages, SujetPuissance, Sujet, TypeLogement } from './types'
import { fmtDate, fmtDateDoc, fmtEuros, fmtInstant, fmtM2, fmtNombre } from './format'
import { AnneesChart } from './AnneesChart'
import { CourbesChart } from './CourbesChart'
import { PuissanceChart } from './PuissanceChart'
import { Tuile } from './Tuile'
import { PrixChart } from './PrixChart'
import { CarteVentes } from './CarteVentes'

function Entete({ s, extra }: { s: Sujet; extra?: React.ReactNode }) {
  return (
    <header className="card-head">
      <h2>{s.titre}</h2>
      <span className="maj">
        {s.statut === 'erreur' ? '⚠ Source indisponible' : s.statut === 'partiel' ? '⚠ Partiel' : null}
        {extra}
      </span>
    </header>
  )
}

export function CarteDvf({ s }: { s: SujetDvf }) {
  const [tout, setTout] = useState(false)
  if (s.statut === 'erreur' || !s.quartier) return <section className="card"><Entete s={s} /><p className="muted">{s.erreur}</p></section>
  const types: TypeLogement[] = ['Appartement']
  const ventes = s.ventes ?? []
  const visibles = tout ? ventes : ventes.slice(0, 8)
  return (
    <section className="card">
      <Entete s={s} extra={<>Dernière vente connue : {fmtDate(s.derniere_vente)}</>} />
      <div className="tiles">
        {types.map(t => s.quartier![t].nombre > 0 && (
          <Tuile key={t} label="Appartements, médiane du quartier" valeur={fmtM2(s.quartier![t].mediane_m2)}
            detail={`${s.quartier![t].nombre} ventes à moins de ${s.rayon_m} m · commune : ${fmtM2(s.commune?.[t].mediane_m2)}`} />
        ))}
      </div>
      <PrixChart stats={s.quartier} />
      {s.centre && <CarteVentes centre={s.centre} rayon={s.rayon_m ?? 600} ventes={ventes} />}
      <h3>Dernières ventes</h3>
      <ul className="ventes">
        {visibles.map(v => (
          <li key={v.id}>
            <span className="v-main">{v.surface} m²{v.pieces ? ` · ${v.pieces} p.` : ''} · <strong>{fmtM2(v.prix_m2)}</strong></span>
            <span className="v-sub">{fmtEuros(v.prix)} · {v.adresse} · {fmtDate(v.date)}</span>
          </li>
        ))}
      </ul>
      {ventes.length > 8 && <button className="lien" onClick={() => setTout(!tout)}>{tout ? 'Voir moins' : `Voir les ${ventes.length} ventes`}</button>}
      <p className="note">
        {s.erreurs?.length ? 'La source DVF n\'a pas répondu à la dernière collecte : les ventes affichées sont les dernières connues. ' : null}
        {s.livraison && `Données publiées le ${fmtDate(s.livraison)}. `}{s.avertissement} Source : {s.sources?.map(x => <a key={x.url} href={x.url} target="_blank" rel="noreferrer">{x.nom}</a>)}
      </p>
    </section>
  )
}

export function CarteCourbes({ s }: { s: SujetCourbes }) {
  const points = s.points ?? [], series = s.series ?? [], unite = s.unite ?? ''
  if (s.statut === 'erreur' || points.length < 2) return <section className="card"><Entete s={s} /><p className="muted">{s.erreur ?? 'Pas encore de données.'}</p></section>
  const dernier = points[points.length - 1]
  const ilYaUnAn = points.find(p => p.date === `${Number(dernier.date.slice(0, 4)) - 1}${dernier.date.slice(4)}`)
  return (
    <section className="card">
      <Entete s={s} extra={<>Au {fmtDate(s.derniere_date)}</>} />
      <div className="tiles deux">
        {series.map((nom, k) => {
          const ecart = ilYaUnAn && Math.round(dernier.valeurs[k] - ilYaUnAn.valeurs[k])
          return <Tuile key={nom} label={nom} valeur={`${fmtNombre(dernier.valeurs[k])} ${unite}`}
            detail={ecart == null ? undefined : `${ecart > 0 ? '+' : ''}${fmtNombre(ecart)} ${unite} en un an`} />
        })}
      </div>
      <CourbesChart titre={s.titre} series={series} points={points} unite={unite} />
      <p className="note">{s.avertissement} Source : {s.sources?.map(x => <a key={x.url} href={x.url} target="_blank" rel="noreferrer">{x.nom}</a>)}</p>
    </section>
  )
}

export function CartePuissance({ s }: { s: SujetPuissance }) {
  const debut = Date.parse(s.debut ?? ''), pas = (s.pas_minutes ?? 15) * 60000, unite = s.unite ?? ''
  const releves = (s.valeurs ?? []).map((v, i) => ({ t: debut + i * pas, v }))
  if (s.statut === 'erreur' || releves.length < 2) return <section className="card"><Entete s={s} /><p className="muted">{s.erreur ?? 'Pas encore de données.'}</p></section>
  return (
    <section className="card">
      <Entete s={s} extra={<>Au {fmtInstant(releves[releves.length - 1].t)}</>} />
      <PuissanceChart titre={s.titre} releves={releves} unite={unite} />
      <p className="note">{s.avertissement} Source : {s.sources?.map(x => <a key={x.url} href={x.url} target="_blank" rel="noreferrer">{x.nom}</a>)}</p>
    </section>
  )
}

export function CarteAnnees({ s }: { s: SujetAnnees }) {
  const annees = s.annees ?? {}, unite = s.unite ?? '', noms = Object.keys(annees).sort()
  if (s.statut === 'erreur' || noms.length === 0) return <section className="card"><Entete s={s} /><p className="muted">{s.erreur ?? 'Pas encore de données.'}</p></section>
  return (
    <section className="card">
      <Entete s={s} extra={<>Au {fmtDate(s.derniere_date)}</>} />
      <AnneesChart titre={s.titre} annees={annees} unite={unite} />
      <p className="note">{s.avertissement} Source : {s.sources?.map(x => <a key={x.url} href={x.url} target="_blank" rel="noreferrer">{x.nom}</a>)}</p>
    </section>
  )
}

export function CartePages({ s }: { s: SujetPages }) {
  const [tout, setTout] = useState(false)
  const items = s.items ?? []
  const nouveaux = items.filter(i => i.nouveau).length
  const visibles = tout ? items : items.slice(0, 10)
  const refusees = (s.pages ?? []).filter(p => p.acces_refuse)
  const lues = (s.pages ?? []).filter(p => !p.acces_refuse)
  return (
    <section className="card">
      <Entete s={s} extra={nouveaux > 0 ? <span className="badge">{nouveaux} nouveau{nouveaux > 1 ? 'x' : ''}</span> : null} />
      {s.statut === 'erreur' && <p className="muted">{s.erreur}</p>}
      {(s.pages ?? []).length === 0 && s.statut !== 'erreur' && <p className="muted">Sources à configurer.</p>}
      <ul className="items">
        {visibles.map(i => (
          <li key={i.url} className={i.nouveau ? 'nouveau' : ''}>
            <a href={i.url} target="_blank" rel="noreferrer">{i.pdf && <span className="pdf">PDF</span>}{i.titre}</a>
            <span className="v-sub">{i.groupe ? `${i.groupe} · ` : ''}{i.publie_le || i.date_doc ? <b className="date">{fmtDateDoc((i.publie_le ?? i.date_doc)!)} · </b> : null}{i.source}{i.vu_le ? ` · repéré le ${fmtDate(i.vu_le)}` : ''}</span>
          </li>
        ))}
      </ul>
      {items.length > 10 && <button className="lien" onClick={() => setTout(!tout)}>{tout ? 'Voir moins' : `Voir les ${items.length} documents`}</button>}
      <div className="sources">
        {lues.length > 0 && <span>Pages suivies :</span>}
        {lues.map(p => (
          <a key={p.url} href={p.url} target="_blank" rel="noreferrer">{p.nom}{p.modifiee_le ? ` (modifiée le ${fmtDate(p.modifiee_le)})` : ''}</a>
        ))}
      </div>
      {refusees.length > 0 && (
        <div className="sources">
          <span>{refusees.length > 1 ? 'Ces sites bloquent' : 'Ce site bloque'} la lecture automatique, à ouvrir directement :</span>
          {refusees.map(p => <a key={p.url} href={p.url} target="_blank" rel="noreferrer">{p.nom}</a>)}
        </div>
      )}
      {s.erreurs?.length ? <p className="note">⚠ {s.erreurs.join(' · ')}</p> : null}
    </section>
  )
}
