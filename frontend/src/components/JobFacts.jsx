import { experienceLabel, salaryLabel, workModeLabel } from '../utils/jobs'

/** Known facts about a job on one line. Missing values are left out, never guessed. */
export default function JobFacts({ job }) {
  const mode = workModeLabel(job.work_mode)
  const facts = [
    job.location,
    job.location.toLowerCase().includes(mode.toLowerCase()) ? '' : mode,
    experienceLabel(job),
    salaryLabel(job),
  ].filter(Boolean)
  return <p className="mt-1 text-sm break-words text-neutral-600">{facts.join(' · ')}</p>
}
