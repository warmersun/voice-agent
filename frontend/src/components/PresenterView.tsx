import { useEffect, useState } from 'react';
import { LessonMarkdown } from '@/components/markdown-content';
import {
  PRESENTER_VIEW_CHANNEL,
  type PresenterChannelMessage,
  type PresenterUpdatePayload,
} from '@/lib/presenter-view-channel';

export function PresenterView() {
  const [update, setUpdate] = useState<PresenterUpdatePayload | null>(null);

  useEffect(() => {
    const channel = new BroadcastChannel(PRESENTER_VIEW_CHANNEL);

    const handleMessage = (event: MessageEvent<PresenterChannelMessage>) => {
      const message = event.data;
      if (message?.type === 'presenter_update') {
        setUpdate(message.payload);
      }
    };

    channel.addEventListener('message', handleMessage);
    channel.postMessage({ type: 'request_state' } satisfies PresenterChannelMessage);

    return () => {
      channel.removeEventListener('message', handleMessage);
      channel.close();
    };
  }, []);

  return (
    <div className="flex h-screen w-full flex-col bg-background text-foreground">
      <header className="shrink-0 border-b border-border px-6 py-3">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Presenter View
            </p>
            <h1 className="text-lg font-semibold">
              {update?.current.title || 'Waiting for slide…'}
            </h1>
          </div>
          {update?.current.slide_path ? (
            <span className="text-xs text-muted-foreground">{update.current.slide_path}</span>
          ) : null}
        </div>
      </header>

      <div className="flex min-h-0 flex-1">
        <section className="flex min-w-0 flex-1 flex-col border-r border-border">
          <div className="shrink-0 border-b border-border px-6 py-2">
            <h2 className="text-sm font-medium text-muted-foreground">Presenter notes</h2>
          </div>
          <div className="flex-1 overflow-y-auto px-6 py-4">
            {update?.presenter_notes ? (
              <LessonMarkdown
                lessonPath={update.lesson_path}
                markdownRelativePath={update.notes_path || 'presenter-notes.md'}
                content={update.presenter_notes}
              />
            ) : (
              <p className="text-sm text-muted-foreground">
                Notes appear here when the agent shows a slide in the main window.
              </p>
            )}
          </div>
        </section>

        <aside className="flex w-[min(100%,24rem)] shrink-0 flex-col bg-muted/20">
          <div className="shrink-0 border-b border-border px-4 py-2">
            <h2 className="text-sm font-medium text-muted-foreground">Next slide</h2>
          </div>
          <div className="flex flex-1 flex-col gap-3 overflow-y-auto p-4">
            {update?.next ? (
              <>
                <h3 className="text-sm font-semibold">{update.next.title}</h3>
                {update.next.caption ? (
                  <p className="text-xs text-muted-foreground">{update.next.caption}</p>
                ) : null}
                {update.next.image_url ? (
                  <img
                    src={update.next.image_url}
                    alt={update.next.caption || update.next.title}
                    className="w-full rounded-md border border-border object-contain"
                  />
                ) : (
                  <p className="text-sm italic text-muted-foreground">No preview image.</p>
                )}
                <span className="text-xs text-muted-foreground">{update.next.slide_path}</span>
              </>
            ) : update ? (
              <p className="text-sm text-muted-foreground">End of deck</p>
            ) : (
              <p className="text-sm text-muted-foreground">Next slide preview will appear here.</p>
            )}
          </div>
        </aside>
      </div>
    </div>
  );
}
