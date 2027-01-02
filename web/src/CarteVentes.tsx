import { MapContainer, TileLayer, CircleMarker, Circle, Popup } from 'react-leaflet'
import { latLng } from 'leaflet'
import 'leaflet/dist/leaflet.css'
import type { Vente } from './types'
import { fmtDate, fmtEuros, fmtM2 } from './format'

function couleurs() {
  const css = getComputedStyle(document.documentElement)
  const v = (n: string) => css.getPropertyValue(n).trim()
  return { s1: v('--series-1'), accent: v('--accent'), surface: v('--surface-1') }
}

export function CarteVentes({ centre, rayon, ventes }: { centre: [number, number]; rayon: number; ventes: Vente[] }) {
  const c = couleurs()
  return (
    <MapContainer bounds={latLng(centre).toBounds(2 * rayon)} scrollWheelZoom={false} className="carte">
      <TileLayer attribution='&copy; contributeurs OpenStreetMap' url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
      <Circle center={centre} radius={rayon} pathOptions={{ color: c.accent, weight: 1.5, dashArray: '4 4', fillOpacity: 0.04 }} />
      {ventes.filter(v => v.lat != null && v.lon != null).map(v => (
        <CircleMarker key={v.id} center={[v.lat!, v.lon!]} radius={6}
          pathOptions={{ color: c.surface, weight: 2, fillColor: c.s1, fillOpacity: 0.9 }}>
          <Popup>
            <strong>{v.surface} m²{v.pieces ? ` · ${v.pieces} p.` : ''}</strong><br />
            {fmtEuros(v.prix)} soit {fmtM2(v.prix_m2)}<br />
            {v.adresse} · {fmtDate(v.date)}
          </Popup>
        </CircleMarker>
      ))}
    </MapContainer>
  )
}
