export interface Source { nom: string; url: string }

export interface Semestre { periode: string; mediane_m2: number | null; nombre: number }
export interface StatType { nombre: number; mediane_m2: number | null; par_semestre: Semestre[] }
export type TypeLogement = 'Appartement'

export interface Vente {
  id: string; date: string; type: TypeLogement; surface: number; pieces: number | null
  prix: number; prix_m2: number; adresse: string; lat: number | null; lon: number | null; distance_m: number | null
}

interface SujetBase { id: string; titre: string; mis_a_jour: string; statut: 'ok' | 'partiel' | 'erreur'; erreur?: string }

export interface SujetDvf extends SujetBase {
  type: 'dvf'
  centre?: [number, number]; rayon_m?: number; derniere_vente?: string | null; livraison?: string; erreurs?: string[]
  quartier?: Record<TypeLogement, StatType>; commune?: Record<TypeLogement, StatType>
  ventes?: Vente[]; sources?: Source[]; avertissement?: string
}

export interface Item { titre: string; url: string; pdf: boolean; source: string; vu_le: string | null; nouveau: boolean; groupe?: string; publie_le?: string; date_doc?: string }
export interface PageSuivie { nom: string; url: string; titre: string; modifiee_le: string | null; acces_refuse?: boolean }

export interface SujetPages extends SujetBase {
  type: 'pages'; pages?: PageSuivie[]; items?: Item[]; erreurs?: string[]
}

/** Une à trois séries de même unité, sur un seul axe. `valeurs` suit l'ordre de `series`. */
export interface SujetCourbes extends SujetBase {
  type: 'courbes'
  unite?: string; derniere_date?: string; series?: string[]
  points?: { date: string; valeurs: number[] }[]
  sources?: Source[]; avertissement?: string
}

/** Relevés à pas régulier depuis `debut` (UTC) ; null quand un relevé manque. */
export interface SujetPuissance extends SujetBase {
  type: 'puissance'
  unite?: string; debut?: string; pas_minutes?: number; valeurs?: (number | null)[]
  sources?: Source[]; avertissement?: string
}

/** Une valeur par jour depuis le 1er janvier de chaque année ; null quand un jour manque. */
export interface SujetAnnees extends SujetBase {
  type: 'annees'
  unite?: string; derniere_date?: string; annees?: Record<string, (number | null)[]>
  sources?: Source[]; avertissement?: string
}

export type Sujet = SujetDvf | SujetPages | SujetCourbes | SujetPuissance | SujetAnnees

export interface Quartier { id: string; nom: string; genere_le: string; demo?: boolean; sujets: Sujet[] }
export interface Index { genere_le: string; demo?: boolean; quartiers: { id: string; nom: string }[] }
