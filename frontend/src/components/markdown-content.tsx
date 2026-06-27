import { useMemo } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';

/** Turn [label](url) into plain text; leave ![images](url) unchanged. */
function stripMarkdownLinks(markdown: string): string {
  return markdown.replace(/(?<!!)\[([^\]]+)\]\([^)]*\)/g, '👉 $1');
}

function resolveRelativeUrl(
  assetUrlPrefix: string,
  markdownRelativePath: string,
  href: string | undefined
): string | undefined {
  if (!href) return undefined;
  if (href.startsWith('#') || /^https?:\/\//i.test(href) || href.startsWith('/')) {
    return href;
  }

  const baseDir = markdownRelativePath.includes('/')
    ? markdownRelativePath.slice(0, markdownRelativePath.lastIndexOf('/') + 1)
    : '';

  const resolved = new URL(href, `https://asset.local/${baseDir}`).pathname.slice(1);
  const prefix = assetUrlPrefix.endsWith('/') ? assetUrlPrefix : `${assetUrlPrefix}/`;
  return `${prefix}${resolved}`;
}

interface MarkdownContentProps {
  assetUrlPrefix: string;
  markdownRelativePath: string;
  content: string;
}

export function MarkdownContent({
  assetUrlPrefix,
  markdownRelativePath,
  content,
}: MarkdownContentProps) {
  const displayContent = useMemo(() => stripMarkdownLinks(content), [content]);

  const components = useMemo<Components>(
    () => ({
      img: ({ src, alt }) => (
        <img
          src={resolveRelativeUrl(assetUrlPrefix, markdownRelativePath, src)}
          alt={alt ?? ''}
          className="mx-auto max-h-[min(70vh,720px)] w-full rounded-md object-contain"
        />
      ),
    }),
    [assetUrlPrefix, markdownRelativePath]
  );

  return (
    <div className="prose prose-sm dark:prose-invert w-full max-w-none">
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components}>
        {displayContent}
      </ReactMarkdown>
    </div>
  );
}

interface LessonMarkdownProps {
  lessonPath: string;
  markdownRelativePath: string;
  content: string;
}

export function LessonMarkdown({
  lessonPath,
  markdownRelativePath,
  content,
}: LessonMarkdownProps) {
  return (
    <MarkdownContent
      assetUrlPrefix={`/lessons/${lessonPath}`}
      markdownRelativePath={markdownRelativePath}
      content={content}
    />
  );
}
