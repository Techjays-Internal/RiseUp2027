import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

// Compact, chat-sized styling for markdown elements. Raw HTML is not rendered (react-markdown default).
const COMPONENTS = {
  p: (props) => <p className="my-1.5 first:mt-0 last:mb-0" {...props} />,
  ul: (props) => <ul className="my-1.5 list-disc space-y-0.5 pl-5" {...props} />,
  ol: (props) => <ol className="my-1.5 list-decimal space-y-0.5 pl-5" {...props} />,
  strong: (props) => <strong className="font-semibold text-zinc-900" {...props} />,
  a: (props) => <a className="font-medium text-brand-700 underline" target="_blank" rel="noreferrer" {...props} />,
  code: (props) => <code className="rounded bg-zinc-200/60 px-1 py-0.5 text-[12px]" {...props} />,
  table: (props) => (
    <div className="scrollbar-thin my-2 overflow-x-auto rounded-lg ring-1 ring-zinc-200">
      <table className="min-w-full text-xs" {...props} />
    </div>
  ),
  thead: (props) => <thead className="bg-zinc-100/80 text-left text-zinc-600" {...props} />,
  th: (props) => <th className="px-2.5 py-1.5 font-medium whitespace-nowrap" {...props} />,
  td: (props) => <td className="border-t border-zinc-200 px-2.5 py-1.5 whitespace-nowrap" {...props} />,
}

export default function Markdown({ children }) {
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
      {children}
    </ReactMarkdown>
  )
}
