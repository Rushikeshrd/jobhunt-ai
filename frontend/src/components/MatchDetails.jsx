import { CRITERIA } from '../utils/jobs'
import ScoreBadge from './ScoreBadge'
import SkillList from './SkillList'

/** One score with its skills and the reason for each part. Children appear beside the score. */
export default function MatchDetails({ match, children }) {
  return (
    <>
      <div className="flex flex-wrap items-center gap-3">
        <ScoreBadge score={match.score} />
        {children}
      </div>
      <div className="mt-4 space-y-2">
        <SkillList label="You have" skills={match.matching_skills} tone="matching" />
        <SkillList label="In your profile, not on this resume" skills={match.profile_only_skills} tone="profile" />
        <SkillList label="Missing" skills={match.missing_skills} tone="missing" />
      </div>
      <dl className="mt-5 divide-y divide-neutral-200 border-t border-neutral-200">
        {Object.entries(CRITERIA).map(([name, label]) => {
          const { score, weight, reason } = match.score_breakdown[name]
          return (
            <div key={name} className="grid gap-x-4 gap-y-1 py-3 text-sm sm:grid-cols-[13rem_4rem_1fr]">
              <dt>
                {label} <span className="text-neutral-600">({weight}% of score)</span>
              </dt>
              <dd className="font-medium tabular-nums">{score}%</dd>
              <dd className="text-neutral-600">{reason}</dd>
            </div>
          )
        })}
      </dl>
    </>
  )
}
