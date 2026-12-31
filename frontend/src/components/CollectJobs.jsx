import { RefreshCw } from 'lucide-react'
import { useState } from 'react'

import { collectJobSource } from '../services/api'

const AT_ONCE = 4

/** Collect every active source, a few at a time, showing progress. */
export default function CollectJobs({ sources, onDone }) {
  const [progress, setProgress] = useState(null)
  const [report, setReport] = useState(null)
  const active = sources.filter((source) => source.is_active)

  const collect = async () => {
    setReport(null)
    const totals = { created: 0, skipped: 0, problems: [] }
    const waiting = [...active]
    let finished = 0
    const showProgress = () => setProgress(`${finished} of ${active.length} sources done`)
    const work = async () => {
      const source = waiting.shift()
      if (!source) return
      try {
        const result = await collectJobSource(source.id)
        totals.created += result.last_result.created ?? 0
        if (result.last_error) totals.problems.push(`${source.name}: ${result.last_error}`)
      } catch (error) {
        if (error.status === 409) totals.skipped += 1
        else totals.problems.push(`${source.name}: ${error.message}`)
      }
      finished += 1
      showProgress()
      await work()
    }
    showProgress()
    await Promise.all(Array.from({ length: AT_ONCE }, work))
    setProgress(null)
    setReport(totals)
    onDone()
  }

  return (
    <div className="flex flex-col items-start gap-2 sm:items-end">
      <button type="button" className="btn btn-primary" disabled={progress !== null || !active.length} onClick={collect}>
        <RefreshCw size={16} aria-hidden="true" className={progress ? 'animate-spin' : ''} />
        {progress ? 'Collecting…' : 'Collect jobs'}
      </button>
      <div role="status" className="text-sm text-neutral-600 sm:text-right">
        {progress}
        {report && (
          <>
            <p>
              {report.created} new {report.created === 1 ? 'job' : 'jobs'}
              {report.skipped > 0 && `. ${report.skipped} of ${active.length} sources skipped: collected recently`}
            </p>
            {report.problems.map((problem) => (
              <p key={problem} className="text-red-700">
                {problem}
              </p>
            ))}
          </>
        )}
      </div>
    </div>
  )
}
