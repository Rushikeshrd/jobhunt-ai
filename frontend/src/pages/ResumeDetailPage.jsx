import { ArrowLeft, Download, RefreshCw } from 'lucide-react'
import { useCallback, useRef, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import ConfirmDialog from '../components/ConfirmDialog'
import ErrorState from '../components/ErrorState'
import ResumeEditor from '../components/ResumeEditor'
import Skeleton from '../components/Skeleton'
import StatusBadge from '../components/StatusBadge'
import useApi from '../hooks/useApi'
import { getResume, replaceResumeFile, resumeFileUrl } from '../services/api'
import { firstMessage } from '../utils/errors'
import { ACCEPTED_FILES, reviewStatus } from '../utils/resumes'

export default function ResumeDetailPage() {
  const { id } = useParams()
  const load = useCallback((signal) => getResume(id, signal), [id])
  const { data, error, loading, retry } = useApi(load)

  return (
    <>
      <Link to="/resumes" className="mb-4 inline-flex items-center gap-1.5 text-sm text-neutral-600 hover:text-neutral-900">
        <ArrowLeft size={15} aria-hidden="true" />
        My Resumes
      </Link>
      {loading && <Skeleton className="h-96" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data && <ResumeDetail key={data.id} initial={data} />}
    </>
  )
}

function ResumeDetail({ initial }) {
  const [resume, setResume] = useState(initial)
  const [fileVersion, setFileVersion] = useState(0)
  const [replacement, setReplacement] = useState(null)
  const [replacing, setReplacing] = useState(false)
  const [replaceError, setReplaceError] = useState(null)
  const fileInput = useRef(null)

  const closeDialog = () => {
    setReplacement(null)
    setReplaceError(null)
  }

  const confirmReplace = async () => {
    setReplacing(true)
    setReplaceError(null)
    try {
      setResume(await replaceResumeFile(resume.id, replacement))
      setFileVersion((n) => n + 1) // Reset the editor with the newly extracted details.
      closeDialog()
    } catch (cause) {
      setReplaceError(firstMessage(cause.details) ?? cause.message)
    } finally {
      setReplacing(false)
    }
  }

  return (
    <>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold break-words">{resume.title}</h1>
            <StatusBadge {...reviewStatus(resume)} />
          </div>
          <p className="mt-1 text-sm break-words text-neutral-600">{resume.original_filename}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="btn" href={resumeFileUrl(resume.id)}>
            <Download size={16} aria-hidden="true" />
            Download original
          </a>
          <button type="button" className="btn" onClick={() => fileInput.current.click()}>
            <RefreshCw size={16} aria-hidden="true" />
            Replace file
          </button>
          <input
            ref={fileInput}
            type="file"
            accept={ACCEPTED_FILES}
            className="hidden"
            aria-label="Replacement file"
            onChange={(event) => {
              setReplacement(event.target.files[0] ?? null)
              event.target.value = '' // Allow choosing the same file again.
            }}
          />
        </div>
      </header>

      {!resume.reviewed_at && (
        <p
          className={`mb-6 rounded-lg border px-4 py-3 text-sm ${
            resume.parse_error ? 'border-red-200 bg-red-50 text-red-800' : 'border-amber-200 bg-amber-50 text-amber-900'
          }`}
        >
          {resume.parse_error ||
            'Automatic extraction can make mistakes. Compare the details with the extracted text, correct them, then save. Only reviewed resumes are matched with jobs.'}
        </p>
      )}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <ResumeEditor key={fileVersion} resume={resume} onSaved={setResume} />
        <details open className="panel order-first xl:sticky xl:top-8 xl:order-none">
          <summary className="cursor-pointer px-4 py-3 text-sm font-medium">Extracted text</summary>
          <pre className="max-h-64 overflow-auto border-t border-neutral-200 p-4 font-sans text-xs break-words whitespace-pre-wrap text-neutral-700 xl:max-h-[75vh]">
            {resume.raw_text || 'No text was found in this file.'}
          </pre>
        </details>
      </div>

      {replacement && (
        <ConfirmDialog
          title={`Replace with "${replacement.name}"?`}
          confirmLabel="Replace file"
          busy={replacing}
          error={replaceError}
          onConfirm={confirmReplace}
          onCancel={closeDialog}
        >
          Details will be extracted again from the new file. The current file and any corrections you made will be lost.
        </ConfirmDialog>
      )}
    </>
  )
}
