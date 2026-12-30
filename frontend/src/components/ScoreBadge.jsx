export default function ScoreBadge({ score }) {
  const tone =
    score >= 75 ? 'bg-green-50 text-green-800' : score >= 60 ? 'bg-blue-50 text-blue-800' : 'bg-neutral-100 text-neutral-700'
  return (
    <span className={`inline-block rounded px-2 py-1 text-sm font-semibold whitespace-nowrap tabular-nums ${tone}`}>
      {Math.round(score)}% match
    </span>
  )
}
