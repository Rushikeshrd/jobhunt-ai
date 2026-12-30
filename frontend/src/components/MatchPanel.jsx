import { useState } from 'react'
import { Link } from 'react-router-dom'

import MatchDetails from './MatchDetails'

/** Why the job matches, with a tab for each resume. The recommended resume comes first. */
export default function MatchPanel({ matches }) {
  const [selected, setSelected] = useState(0)
  if (!matches.length) {
    return (
      <p className="panel mb-6 p-5 text-sm text-neutral-600">
        No match score yet.{' '}
        <Link to="/resumes" className="text-blue-800 underline">
          Save a resume as reviewed
        </Link>{' '}
        to compare it with this job.
      </p>
    )
  }

  const match = matches[selected]
  return (
    <section className="panel mb-6 p-5" aria-label="Match details">
      <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Compare resumes">
        {matches.map((item, index) => (
          <button
            key={item.resume.id}
            type="button"
            aria-pressed={index === selected}
            className={`btn ${index === selected ? 'border-blue-700 bg-blue-50 hover:bg-blue-50' : ''}`}
            onClick={() => setSelected(index)}
          >
            {item.resume.title}
            <span className="text-neutral-600 tabular-nums">{Math.round(item.score)}%</span>
            {item.is_recommended && matches.length > 1 && <span className="text-xs text-green-800">Recommended</span>}
          </button>
        ))}
      </div>
      <MatchDetails match={match} />
    </section>
  )
}
