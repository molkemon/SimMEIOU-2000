import { Braces, ChartLine, FlaskConical, GitCompareArrows, Landmark, ListVideo, type LucideIcon, Map, PackageCheck, Table2 } from 'lucide-react'

export const VIEWS: { id: string; label: string; icon: LucideIcon }[] = [
  { id: 'map', label: 'Map', icon: Map }, { id: 'build', label: 'Build', icon: FlaskConical }, { id: 'runs', label: 'Runs', icon: ListVideo }, { id: 'charts', label: 'Charts', icon: ChartLine },
  { id: 'tables', label: 'Tables', icon: Table2 }, { id: 'compare', label: 'Compare', icon: GitCompareArrows }, { id: 'history', label: 'History', icon: Landmark }, { id: 'output', label: 'Check & export', icon: PackageCheck }, { id: 'code', label: 'Code', icon: Braces },
]
