import { Link } from 'react-router-dom'

import useApi from '../hooks/useApi'
import { getTailoredResumes } from '../services/api'
import { formatDateTime } from '../utils/format'
import { versionStatus } from '../utils/resumes'
import DownloadButtons from './DownloadButtons'
import ErrorState from './ErrorState'
import ScoreBadge from './ScoreBadge'
import Skeleton from './Skeleton'
import StatusBadge from './StatusBadge'

const loadAll = (signal) => getTailoredResumes(null, signal)

export function TailoredList({ versions, showJob }) {
  return (
    <ul className="panel divide-y divide-neutral-200">
      {versions.map((version) => (
        <li key={version.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
          <div className="min-w-0 flex-1 basis-64">
            <Link to={`/tailored/${version.id}`} className="font-medium text-blue-800 hover:underline">
              {showJob ? `${version.job.title}, ${version.job.company}` : `Version ${version.version_number}`}
            </Link>
            <p className="mt-0.5 text-sm break-words text-neutral-600">
              {showJob && `Version ${version.version_number} · `}From {version.source_title} · Updated{' '}
              {formatDateTime(version.updated_at)}
            </p>
          </div>
          <ScoreBadge score={version.match.score} />
          <StatusBadge {...versionStatus(version)} />
          <div className="flex gap-2">
            <DownloadButtons version={version} />
          </div>
        </li>
      ))}
    </ul>
  )
}

export default function TailoredResumes() {
  const { data, error, loading, retry } = useApi(loadAll)
  return (
    <section className="mt-10">
      <h2 className="mb-1 text-lg font-semibold">Resume versions</h2>
      <p className="mb-4 text-sm text-neutral-600">Resumes tailored to a specific job.</p>
      {loading && <Skeleton className="h-24" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data?.length === 0 && (
        <p className="panel p-5 text-sm text-neutral-600">
          None yet. Choose Tailor on a job in{' '}
          <Link to="/jobs" className="text-blue-800 underline">
            All Jobs
          </Link>
          .
        </p>
      )}
      {data?.length > 0 && <TailoredList versions={data} showJob />}
    </section>
  )
}
