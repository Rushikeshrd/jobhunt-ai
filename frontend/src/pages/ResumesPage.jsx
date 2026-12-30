import { Download, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'

import ConfirmDialog from '../components/ConfirmDialog'
import EmptyState from '../components/EmptyState'
import ErrorState from '../components/ErrorState'
import PageHeader from '../components/PageHeader'
import ResumeUploadForm from '../components/ResumeUploadForm'
import Skeleton from '../components/Skeleton'
import StatusBadge from '../components/StatusBadge'
import TailoredResumes from '../components/TailoredResumes'
import useApi from '../hooks/useApi'
import { deleteResume, getResumes, resumeFileUrl } from '../services/api'
import { formatDate } from '../utils/format'
import { categoryLabel, formatSize, reviewStatus } from '../utils/resumes'

export default function ResumesPage() {
  const { data, error, loading, retry } = useApi(getResumes)
  const [deleting, setDeleting] = useState(null)
  const navigate = useNavigate()

  return (
    <>
      <PageHeader title="My Resumes" description="Upload each resume once, then check the details that were extracted." />
      <h2 className="sr-only">Original resumes</h2>
      <ResumeUploadForm onUploaded={(resume) => navigate(`/resumes/${resume.id}`)} />

      {loading && <Skeleton className="h-32" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data?.length === 0 && (
        <EmptyState title="No resumes yet">Upload your first resume above to extract its details.</EmptyState>
      )}
      {data?.length > 0 && (
        <ul className="panel divide-y divide-neutral-200">
          {data.map((resume) => (
            <li key={resume.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
              <div className="min-w-0 flex-1 basis-64">
                <Link to={`/resumes/${resume.id}`} className="font-medium text-blue-800 hover:underline">
                  {resume.title}
                </Link>
                <p className="mt-0.5 text-sm break-words text-neutral-600">
                  {categoryLabel(resume.category)} · {resume.original_filename} · {formatSize(resume.file_size)} · Added{' '}
                  {formatDate(resume.created_at)}
                </p>
              </div>
              <StatusBadge {...reviewStatus(resume)} />
              <div className="flex gap-2">
                <a className="btn" href={resumeFileUrl(resume.id)} title="Download original" aria-label={`Download ${resume.title}`}>
                  <Download size={16} aria-hidden="true" />
                </a>
                <button
                  type="button"
                  className="btn"
                  title="Delete"
                  aria-label={`Delete ${resume.title}`}
                  onClick={() => setDeleting(resume)}
                >
                  <Trash2 size={16} aria-hidden="true" />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}

      <TailoredResumes />

      {deleting && (
        <DeleteDialog
          resume={deleting}
          onClose={() => setDeleting(null)}
          onDeleted={() => {
            setDeleting(null)
            retry()
          }}
        />
      )}
    </>
  )
}

function DeleteDialog({ resume, onClose, onDeleted }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const confirm = async () => {
    setBusy(true)
    try {
      await deleteResume(resume.id)
      onDeleted()
    } catch (cause) {
      setError(cause.message)
      setBusy(false)
    }
  }

  return (
    <ConfirmDialog
      title={`Delete "${resume.title}"?`}
      confirmLabel="Delete resume"
      danger
      busy={busy}
      error={error}
      onConfirm={confirm}
      onCancel={onClose}
    >
      The uploaded file and its extracted details will be permanently removed. Tailored versions made from it are kept.
    </ConfirmDialog>
  )
}
