import { useCallback, useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import useApi from '../hooks/useApi'
import { createTailoredResume, getAiStatus, getTailoredResumes } from '../services/api'
import { firstMessage } from '../utils/errors'
import ErrorState from './ErrorState'
import Field from './Field'
import { TailoredList } from './TailoredResumes'

/** Create a resume version for one job, and list the versions made so far. */
export default function TailorPanel({ job }) {
  const load = useCallback((signal) => getTailoredResumes(job.id, signal), [job.id])
  const versions = useApi(load)
  const ai = useApi(getAiStatus)
  const navigate = useNavigate()
  const { hash } = useLocation()
  const section = useRef(null)
  const [resumeId, setResumeId] = useState(job.matches[0]?.resume.id)
  const [wantsAi, setWantsAi] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const useAi = wantsAi && Boolean(ai.data?.available)

  useEffect(() => {
    if (hash === '#tailor') section.current?.scrollIntoView()
  }, [hash])

  if (!job.matches.length) return null

  const create = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      const version = await createTailoredResume({ job: job.id, resume: resumeId, use_ai: useAi })
      navigate(`/tailored/${version.id}`)
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
      setBusy(false)
    }
  }

  return (
    <section ref={section} className="mb-6 scroll-mt-6">
      <h2 className="mb-3 font-medium">Tailor a resume for this job</h2>
      <form onSubmit={create} className="panel mb-3 p-5">
        <fieldset disabled={busy} className="flex flex-wrap items-end gap-5">
          <div className="min-w-56">
            <Field label="Start from">
              {(control) => (
                <select {...control} className="input" value={resumeId} onChange={(event) => setResumeId(event.target.value)}>
                  {job.matches.map(({ resume, score, is_recommended: recommended }) => (
                    <option key={resume.id} value={resume.id}>
                      {resume.title} ({Math.round(score)}%{recommended ? ', recommended' : ''})
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </div>
          <button type="submit" className="btn btn-primary">
            {busy ? (useAi ? 'Writing suggestions…' : 'Creating…') : 'Create tailored version'}
          </button>
        </fieldset>
        <label className="mt-4 flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4 accent-blue-700"
            checked={useAi}
            disabled={busy || !ai.data?.available}
            onChange={(event) => setWantsAi(event.target.checked)}
          />
          <span>
            Improve wording with AI
            <span className="block text-neutral-600">
              {ai.data && !ai.data.available
                ? 'Not set up. Add GROQ_API_KEY to .env and restart the backend. You can still reorder and edit without AI.'
                : `Sends your work history, projects and skills to ${ai.data?.name ?? 'the AI provider'}, without your contact details.`}
            </span>
          </span>
        </label>
        {error && (
          <p role="alert" className="mt-4 text-sm text-red-700">
            {error}
          </p>
        )}
      </form>
      {versions.error && <ErrorState error={versions.error} onRetry={versions.retry} />}
      {versions.data?.length > 0 && <TailoredList versions={versions.data} />}
    </section>
  )
}
