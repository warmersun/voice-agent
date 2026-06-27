import { MarkdownContent } from '@/components/markdown-content';

export interface MarkdownDocument {
  path: string;
  title: string;
  content: string;
  truncated: boolean;
  assetBasePath: string;
}

function workspaceAssetPrefix(assetBasePath: string): string {
  const dir = assetBasePath.includes('/')
    ? assetBasePath.slice(0, assetBasePath.lastIndexOf('/') + 1)
    : '';
  return `/workspace/${dir}`;
}

export function MarkdownDocumentPanel({ document }: { document: MarkdownDocument }) {
  return (
    <section className="w-full rounded-lg border border-border bg-card p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{document.title}</h3>
        <span className="text-xs uppercase tracking-wide text-muted-foreground font-mono">
          {document.path}
        </span>
      </div>
      <div className="overflow-y-auto">
        <MarkdownContent
          assetUrlPrefix={workspaceAssetPrefix(document.assetBasePath)}
          markdownRelativePath={document.assetBasePath}
          content={document.content}
        />
      </div>
      {document.truncated ? (
        <p className="mt-3 text-xs text-muted-foreground">
          Document truncated for display; agent may not have full content on screen.
        </p>
      ) : null}
    </section>
  );
}
