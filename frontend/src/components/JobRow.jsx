import { ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'

import { formatDate } from '../utils/format'
import JobFacts from './JobFacts'
import SaveJobButton from './SaveJobButton'
import ScoreBadge from './ScoreBadge'
import SkillList from './SkillList'

export default function JobRow({ job, onStatusChange }) {
  const { match } = job
  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 px-5 py-4">
      <div className="min-w-0 flex-1 basis-72">
        <Link to={`/jobs/${job.id}`} className="font-medium text-blue-800 hover:underline">
          {job.title}
        </Link>
        <p className="text-sm">{job.company}</p>
        <JobFacts job={job} />
        {match && (
          <div className="mt-2 space-y-1.5">
            <SkillList label="You have" skills={match.matching_skills} tone="matching" limit={6} />
            <SkillList label="Missing" skills={match.missing_skills} tone="missing" limit={6} />
          </div>
        )}
        <p className="mt-2 text-xs text-neutral-600">
          {match && (
            <>
              Best resume:{' '}
              <Link to={`/resumes/${match.resume.id}`} className="underline hover:text-neutral-900">
                {match.resume.title}
              </Link>
              {' · '}
            </>
          )}
          {job.posted_at && `Posted ${formatDate(job.posted_at)} · `}Source: {job.source}
        </p>
      </div>
      <div className="flex flex-col gap-3 sm:items-end">
        {match && <ScoreBadge score={match.score} />}
        <div className="flex flex-wrap items-center gap-2">
          <SaveJobButton job={job} onChange={onStatusChange} />
          {match && (
            <Link className="btn" to={`/jobs/${job.id}#tailor`} aria-label={`Tailor a resume for ${job.title} at ${job.company}`}>
              Tailor
            </Link>
          )}
          <Link className="btn" to={`/jobs/${job.id}#contacts`} aria-label={`Contacts for ${job.title} at ${job.company}${job.contact_count ? `, ${job.contact_count} saved` : ''}`}>
            Contacts{job.contact_count > 0 && ` (${job.contact_count})`}
          </Link>
          <a
            className="btn"
            href={job.application_url}
            target="_blank"
            rel="noopener noreferrer"
            aria-label={`Apply for ${job.title} at ${job.company} (opens a new tab)`}
          >
            Apply
            <ExternalLink size={15} aria-hidden="true" />
          </a>
        </div>
      </div>
    </li>
  )
}
