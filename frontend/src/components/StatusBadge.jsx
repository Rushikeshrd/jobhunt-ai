export default function StatusBadge({ label, className }) {
  return <span className={`inline-block rounded px-2 py-0.5 text-xs font-medium whitespace-nowrap ${className}`}>{label}</span>
}
