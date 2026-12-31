import { Link } from 'react-router-dom'

import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import FollowUpButton from '../components/FollowUpButton'
import PageHeader from '../components/PageHeader'
import Skeleton from '../components/Skeleton'
import StatusBadge from '../components/StatusBadge'
import useApi from '../hooks/useApi'
import { getOutreach } from '../services/api'
import { formatDateTime } from '../utils/format'
import { emailStatus, kindLabel } from '../utils/outreach'

export default function OutreachPage() {
  const { data, error, loading, retry } = useApi(getOutreach)
  return (
    <>
      <PageHeader title="Outreach History" description="Drafts and emails you have sent to HR and employees." />
      {loading && <Skeleton className="h-64" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data?.length === 0 && (
        <EmptyState
          title="No emails yet"
          action={
            <Link className="btn" to="/jobs">
              Go to All Jobs
            </Link>
          }
        >
          Open a job, find a contact, then choose Write email or Ask for referral.
        </EmptyState>
      )}
      {data?.length > 0 && (
        <ul className="panel divide-y divide-neutral-200">
          {data.map((email) => (
            <li key={email.id} className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2 px-5 py-4">
              <div className="min-w-0 flex-1 basis-64">
                <Link to={`/outreach/${email.id}`} className="font-medium break-words text-blue-800 hover:underline">
                  {email.subject}
                </Link>
                <p className="mt-0.5 text-sm break-words">
                  {email.recipient_name && `${email.recipient_name}, `}
                  {email.recipient_email}
                </p>
                <p className="mt-0.5 text-sm text-neutral-600">
                  {kindLabel(email.kind)}
                  {email.is_follow_up && ' follow-up'} ·{' '}
                  <Link to={`/jobs/${email.job.id}`} className="underline">
                    {email.job.title}, {email.job.company}
                  </Link>{' '}
                  · {email.sent_at ? `Sent ${formatDateTime(email.sent_at)}` : `Updated ${formatDateTime(email.updated_at)}`}
                  {email.followed_up_at && ` · Followed up ${formatDateTime(email.followed_up_at)}`}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-3">
                <StatusBadge {...emailStatus(email)} />
                {email.can_follow_up && !email.is_follow_up && (
                  <FollowUpButton emailId={email.id} recipient={email.recipient_name || email.recipient_email} />
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
