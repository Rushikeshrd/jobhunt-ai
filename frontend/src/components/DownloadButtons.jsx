import { Download } from 'lucide-react'

import { tailoredFileUrl } from '../services/api'

export default function DownloadButtons({ version }) {
  if (version.status !== 'final') return null
  return ['docx', 'pdf'].map((kind) => (
    <a key={kind} className="btn" href={tailoredFileUrl(version.id, kind)}>
      <Download size={15} aria-hidden="true" />
      {kind.toUpperCase()}
    </a>
  ))
}
