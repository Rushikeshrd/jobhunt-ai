import { Upload } from 'lucide-react'
import { useState } from 'react'

import { uploadResume } from '../services/api'
import { firstMessage } from '../utils/errors'
import { ACCEPTED_FILES, CATEGORIES } from '../utils/resumes'
import Field from './Field'

export default function ResumeUploadForm({ onUploaded }) {
  const [file, setFile] = useState(null)
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('backend')
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (!file) {
      setError({ details: { file: ['Choose a PDF or DOCX file.'] } })
      return
    }
    setError(null)
    setUploading(true)
    try {
      onUploaded(await uploadResume({ file, title, category }))
    } catch (cause) {
      setError(cause)
      setUploading(false)
    }
  }

  return (
    <form onSubmit={handleSubmit} noValidate className="panel mb-6 p-5">
      <h2 className="mb-4 font-medium">Upload a resume</h2>
      <fieldset disabled={uploading} className="grid gap-5 md:grid-cols-3">
        <Field label="File" hint="PDF or DOCX." error={firstMessage(error?.details?.file)}>
          {(control) => (
            <input
              {...control}
              type="file"
              accept={ACCEPTED_FILES}
              className="input file:mr-3 file:rounded file:border-0 file:bg-neutral-100 file:px-2 file:py-0.5 file:text-sm"
              onChange={(event) => {
                setFile(event.target.files[0] ?? null)
                setError(null)
              }}
            />
          )}
        </Field>
        <Field label="Name" hint="Optional. Defaults to the file name." error={firstMessage(error?.details?.title)}>
          {(control) => (
            <input
              {...control}
              className="input"
              maxLength={150}
              value={title}
              onChange={(event) => setTitle(event.target.value)}
            />
          )}
        </Field>
        <Field label="Category">
          {(control) => (
            <select {...control} className="input" value={category} onChange={(event) => setCategory(event.target.value)}>
              {CATEGORIES.map(({ value, label }) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
      </fieldset>
      <div className="mt-4 flex items-center gap-4">
        <button type="submit" className="btn btn-primary" disabled={uploading}>
          <Upload size={16} aria-hidden="true" />
          {uploading ? 'Uploading…' : 'Upload'}
        </button>
        {error && !error.details && (
          <p role="alert" className="text-sm text-red-700">
            {error.message}
          </p>
        )}
      </div>
    </form>
  )
}
