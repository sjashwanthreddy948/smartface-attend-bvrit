/**
 * Format UTC ISO timestamps into Indian Standard Time (Asia/Kolkata).
 * All database timestamps are stored in UTC and converted only for presentation.
 */
export function formatIST(isoString?: string | null): string {
  if (!isoString) return '—'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return '—'

  return new Intl.DateTimeFormat('en-IN', {
    timeZone: 'Asia/Kolkata',
    dateStyle: 'medium',
    timeStyle: 'medium',
    hour12: true,
  }).format(date) + ' IST'
}
