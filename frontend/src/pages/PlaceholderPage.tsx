import { Clock } from 'lucide-react'

interface PlaceholderPageProps {
  title: string
  phase: string
  description: string
}

export function PlaceholderPage({ title, phase, description }: PlaceholderPageProps) {
  return (
    <div className="max-w-2xl rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-3">
      <div className="flex items-center gap-2 text-amber-700">
        <Clock className="h-5 w-5" />
        <span className="rounded-full bg-amber-50 border border-amber-200 px-2.5 py-0.5 text-xs font-semibold">
          Scheduled for {phase}
        </span>
      </div>
      <h2 className="text-lg font-bold text-slate-900">{title}</h2>
      <p className="text-sm text-slate-600">{description}</p>
    </div>
  )
}
