export function Tuile({ label, valeur, detail }: { label: string; valeur: string; detail?: string }) {
  return <div className="tile"><span className="tile-label">{label}</span><span className="tile-value">{valeur}</span>{detail && <span className="tile-detail">{detail}</span>}</div>
}
