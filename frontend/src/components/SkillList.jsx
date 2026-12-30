const TONES = {
  matching: 'bg-green-50 text-green-900',
  missing: 'bg-neutral-100 text-neutral-700',
  profile: 'bg-amber-50 text-amber-900',
}

/** Labelled skills. With `limit`, the rest are summarized as a count. */
export default function SkillList({ label, skills, tone, limit = Infinity }) {
  if (!skills.length) return null
  const hidden = skills.slice(limit)
  return (
    <div className="flex flex-wrap items-baseline gap-1.5 text-xs">
      <span className="text-neutral-600">{label}:</span>
      {skills.slice(0, limit).map((skill) => (
        <span key={skill} className={`rounded px-1.5 py-0.5 ${TONES[tone]}`}>
          {skill}
        </span>
      ))}
      {hidden.length > 0 && (
        <span className="text-neutral-600" title={hidden.join(', ')}>
          +{hidden.length} more
        </span>
      )}
    </div>
  )
}
