import { ArrowLeft, ExternalLink, Users } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import ContactsPanel from '../components/ContactsPanel'
import ErrorState from '../components/ErrorState'
import JobFacts from '../components/JobFacts'
import JobStatusSelect from '../components/JobStatusSelect'
import MatchPanel from '../components/MatchPanel'
import Skeleton from '../components/Skeleton'
import TailorPanel from '../components/TailorPanel'
import useApi from '../hooks/useApi'
import { getJob } from '../services/api'
import { formatDate, formatDateTime } from '../utils/format'

const NAMED_SITES = ['Himalayas', 'LinkedIn', 'Naukri']
const NEVER_CHECKED = ['LinkedIn', 'Naukri', 'Added by you']

export default function JobDetailPage() {
  const { id } = useParams()
  const navigate = useNavigate()
  const load = useCallback((signal) => getJob(id, signal), [id])
  const { data: job, error, loading, retry } = useApi(load)
  const neverChecked = NEVER_CHECKED.includes(job?.source)
  // Going back keeps the search and page; a directly opened link has no history.
  const goBack = () => (window.history.state?.idx > 0 ? navigate(-1) : navigate('/jobs'))

  return (
    <>
      <button type="button" onClick={goBack} className="mb-4 inline-flex items-center gap-1.5 text-sm text-neutral-600 hover:text-neutral-900">
        <ArrowLeft size={15} aria-hidden="true" />
        Back to jobs
      </button>
      {loading && <Skeleton className="h-96" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {job && (
        <article>
          <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
            <div className="min-w-0 flex-1 basis-72">
              <h1 className="text-xl font-semibold break-words">{job.title}</h1>
              <p className="mt-1">{job.company}</p>
              <JobFacts job={job} />
              <p className="mt-1 text-xs text-neutral-600">
                {job.posted_at && `Posted ${formatDate(job.posted_at)} · `}Source: {job.source} · {neverChecked ? 'Added' : 'Last checked'}{' '}
                {formatDateTime(job.last_collected_at)}
              </p>
            </div>
            <div className="flex flex-wrap items-end gap-3">
              <JobStatusSelect job={job} />
              <Link className="btn" to="#contacts" replace>
                <Users size={15} aria-hidden="true" />
                {job.contact_count > 0 ? 'View contacts' : 'Find contacts'}
              </Link>
              <a className="btn btn-primary" href={job.application_url} target="_blank" rel="noopener noreferrer">
                Apply on {NAMED_SITES.includes(job.source) ? job.source : 'company page'}
                <ExternalLink size={15} aria-hidden="true" />
              </a>
            </div>
          </header>
          {!job.is_active && (
            <p className="mb-6 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
              {neverChecked
                ? 'This job was added over 45 days ago, so it is hidden from All Jobs. It may have closed.'
                : 'This job is no longer listed by its source, or no longer fits your source filters.'}
            </p>
          )}
          <MatchPanel matches={job.matches} />
          <TailorPanel job={job} />
          <ContactsPanel key={job.id} job={job} />
          <h2 className="mb-3 font-medium">Job description</h2>
          <div className="panel p-6 text-sm leading-relaxed break-words whitespace-pre-line">
            {job.description ||
              (neverChecked
                ? 'No description yet. Open the job, then add its text with Save a job, using the same link. The match score will improve.'
                : 'The source did not provide a description.')}
          </div>
        </article>
      )}
    </>
  )
}
