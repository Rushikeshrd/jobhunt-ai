/** Job details that a page's address and title reveal. The user checks them before saving. */
export function readPage(hash) {
  const params = new URLSearchParams(hash.replace(/^#/, ''))
  const url = params.get('url') ?? ''
  const page = (params.get('title') ?? '').replace(/^\(\d+\+?\)\s*/, '').trim()
  const job = { url, title: '', company: '', location: '', work_mode: '', description: params.get('text') ?? '' }
  const { hostname, pathname } = URL.canParse(url) ? new URL(url) : { hostname: '', pathname: '' }

  if (/(^|\.)linkedin\.com$/.test(hostname)) {
    // On a search page the title describes the search, not the open job.
    if (!pathname.startsWith('/jobs/view/')) return job
    const [first, second] = page.split(' | ')
    const hiring = first.match(/^(.+?) hiring (.+) in (.+)$/)
    if (hiring) return { ...job, company: hiring[1], title: hiring[2], location: hiring[3] }
    return { ...job, title: first, company: second === 'LinkedIn' ? '' : (second ?? '') }
  }
  return { ...job, title: page.split(/\s+[|–—-]\s+/)[0] }
}

/**
 * A bookmark that opens the save form with the current page's address, title and selected text.
 * It runs only when clicked and reads nothing else from the page.
 */
export function bookmarkCode(origin) {
  const code = `(()=>{const p=new URLSearchParams({url:location.href,title:document.title,text:String(getSelection()).slice(0,50000)});const u=${JSON.stringify(`${origin}/jobs/new#`)}+p;window.open(u)||(location.href=u)})()`
  return `javascript:${encodeURIComponent(code)}`
}
