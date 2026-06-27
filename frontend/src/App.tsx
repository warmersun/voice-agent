import { useCallback, useEffect, useRef, useState } from 'react';
import {
  useSession,
  useVoiceAssistant,
  useSessionContext,
} from '@livekit/components-react';
import { TokenSource, ConnectionState } from 'livekit-client';
import { AgentSessionProvider } from '@/components/agents-ui/agent-session-provider';
import { AgentAudioVisualizerBar } from '@/components/agents-ui/agent-audio-visualizer-bar';
import { AgentControlBar } from '@/components/agents-ui/agent-control-bar';
import { StartAudioButton } from '@/components/agents-ui/start-audio-button';
import { useUiEvents, type UiEvent } from '@/hooks/use-ui-events';
import {
  PRESENTER_VIEW_CHANNEL,
  type PresenterChannelMessage,
  type PresenterUpdatePayload,
} from '@/lib/presenter-view-channel';
import {
  APP_TITLE,
  APP_TAGLINE,
  ENABLE_PRESENTER_VIEW,
  FIXED_ROOM_NAME,
} from '@/lib/app-config';

import { Button } from '@/components/ui/button';
import {
  MarkdownDocumentPanel,
  type MarkdownDocument,
} from '@/components/MarkdownDocumentPanel';

const AGENT_NAME = import.meta.env.VITE_LIVEKIT_AGENT_NAME || 'grok-voice-app';

const tokenSource = TokenSource.custom(async () => {
  const response = await fetch('/getToken', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(FIXED_ROOM_NAME ? { room_name: FIXED_ROOM_NAME } : {}),
  });
  if (!response.ok) {
    throw new Error(`Token request failed: ${response.status}`);
  }
  const data = (await response.json()) as {
    server_url: string;
    participant_token: string;
  };
  return {
    serverUrl: data.server_url,
    participantToken: data.participant_token,
  };
});

interface SlidePayload {
  slide_path: string;
  order: number;
  title: string;
  caption: string;
  image_url: string;
  visual_type?: string;
}

interface DisplayedSlide extends SlidePayload {
  key: string;
}

interface DisplayedMarkdown extends MarkdownDocument {
  key: string;
}

function WelcomeScreen({
  onStart,
  isStarting,
  error,
  roomName,
}: {
  onStart: () => void;
  isStarting: boolean;
  error: string | null;
  roomName?: string;
}) {
  return (
    <div className="flex items-center justify-center min-h-screen">
      <div className="flex flex-col items-center gap-4 max-w-md text-center px-4">
        <h1 className="text-2xl font-bold">{APP_TITLE}</h1>
        <p className="text-muted-foreground text-sm">{APP_TAGLINE}</p>
        {roomName && (
          <p className="text-muted-foreground text-xs">
            Room: <span className="font-mono text-foreground">{roomName}</span>
          </p>
        )}
        <button
          type="button"
          onClick={onStart}
          disabled={isStarting}
          className="px-6 py-3 bg-primary text-primary-foreground rounded-lg text-lg font-medium hover:opacity-90 transition-opacity disabled:opacity-50"
        >
          {isStarting ? 'Connecting...' : 'Start Session'}
        </button>
        {error && <p className="text-destructive text-sm">{error}</p>}
      </div>
    </div>
  );
}

function SlideBlock({
  slide,
  onImageLoad,
}: {
  slide: DisplayedSlide;
  onImageLoad?: () => void;
}) {
  return (
    <section className="w-full rounded-lg border border-border bg-card p-4 shadow-sm">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{slide.title}</h3>
        <span className="text-xs uppercase tracking-wide text-muted-foreground">
          {slide.slide_path}
          {slide.visual_type ? ` · ${slide.visual_type}` : ''}
        </span>
      </div>

      {slide.caption && (
        <p className="mb-3 text-sm text-muted-foreground">{slide.caption}</p>
      )}

      {slide.image_url ? (
        <img
          src={slide.image_url}
          alt={slide.caption || slide.title}
          onLoad={onImageLoad}
          className="mx-auto w-full max-h-[min(70vh,720px)] rounded-md object-contain"
        />
      ) : (
        <p className="text-sm italic text-muted-foreground">No image for this slide.</p>
      )}
    </section>
  );
}

function SessionPanel() {
  const { state, audioTrack } = useVoiceAssistant();
  const { room, isConnected, end } = useSessionContext();

  const [selectedDeckTitle, setSelectedDeckTitle] = useState('');
  const [displayedSlides, setDisplayedSlides] = useState<DisplayedSlide[]>([]);
  const [displayedMarkdown, setDisplayedMarkdown] = useState<DisplayedMarkdown[]>([]);
  const [statusMessage, setStatusMessage] = useState('Waiting for agent...');
  const [hasPresenterContent, setHasPresenterContent] = useState(false);

  const scrollContainerRef = useRef<HTMLDivElement>(null);
  const deckPathRef = useRef('');
  const presenterUpdateRef = useRef<PresenterUpdatePayload | null>(null);
  const presenterChannelRef = useRef<BroadcastChannel | null>(null);
  const [scrollToPath, setScrollToPath] = useState<string | null>(null);

  const postPresenterUpdate = useCallback((payload: PresenterUpdatePayload) => {
    presenterUpdateRef.current = payload;
    presenterChannelRef.current?.postMessage({
      type: 'presenter_update',
      payload,
    } satisfies PresenterChannelMessage);
  }, []);

  useEffect(() => {
    if (!ENABLE_PRESENTER_VIEW) return;

    const channel = new BroadcastChannel(PRESENTER_VIEW_CHANNEL);
    presenterChannelRef.current = channel;

    const handleMessage = (event: MessageEvent<PresenterChannelMessage>) => {
      if (event.data?.type !== 'request_state') return;
      const cached = presenterUpdateRef.current;
      if (!cached) return;
      channel.postMessage({
        type: 'presenter_update',
        payload: cached,
      } satisfies PresenterChannelMessage);
    };

    channel.addEventListener('message', handleMessage);
    return () => {
      channel.removeEventListener('message', handleMessage);
      channel.close();
      presenterChannelRef.current = null;
    };
  }, []);

  const openPresenterView = useCallback(() => {
    window.open('/?view=presenter', 'presenter-view', 'popup,width=1100,height=800');
  }, []);

  const scrollToBottom = useCallback(() => {
    const container = scrollContainerRef.current;
    if (!container) return;
    requestAnimationFrame(() => {
      container.scrollTo({ top: container.scrollHeight, behavior: 'smooth' });
    });
  }, []);

  const handleUiEvent = useCallback((parsed: UiEvent) => {
    const eventType = parsed.type;
    const payload = parsed.payload;

    if (eventType === 'ui.lesson_selected') {
      const newPath = (payload.lesson_path as string) || '';
      deckPathRef.current = newPath;
      setSelectedDeckTitle((payload.title as string) || '');
      return;
    }

    if (eventType === 'ui.lesson_resource_append') {
      const newPath = (payload.lesson_path as string) || '';
      const slide = payload.slide as SlidePayload | undefined;
      if (!slide) return;

      const pathChanged = newPath !== deckPathRef.current;
      deckPathRef.current = newPath;
      setSelectedDeckTitle((payload.title as string) || '');
      setHasPresenterContent(true);

      const key = slide.slide_path;
      setScrollToPath(key);
      setDisplayedSlides((current) => {
        if (pathChanged) {
          return [{ ...slide, key }];
        }
        if (current.some((item) => item.key === key)) {
          return current;
        }
        return [...current, { ...slide, key }];
      });
      return;
    }

    if (eventType === 'ui.status') {
      setStatusMessage((payload.message as string) || '');
      return;
    }

    if (eventType === 'ui.markdown_display') {
      const path = (payload.path as string) || '';
      if (!path) return;

      const doc: DisplayedMarkdown = {
        key: path,
        path,
        title: (payload.title as string) || path,
        content: (payload.content as string) || '',
        truncated: Boolean(payload.truncated),
        assetBasePath: (payload.asset_base_path as string) || path,
      };

      setScrollToPath(path);
      setDisplayedMarkdown((current) => {
        const existingIndex = current.findIndex((item) => item.key === path);
        if (existingIndex >= 0) {
          const next = [...current];
          next[existingIndex] = doc;
          return next;
        }
        return [...current, doc];
      });
      return;
    }

    if (eventType === 'ui.presenter_update' && ENABLE_PRESENTER_VIEW) {
      setHasPresenterContent(true);
      postPresenterUpdate(payload as unknown as PresenterUpdatePayload);
    }
  }, [postPresenterUpdate]);

  useUiEvents(room, handleUiEvent);

  useEffect(() => {
    if (scrollToPath == null) return;
    scrollToBottom();
  }, [scrollToPath, displayedSlides, displayedMarkdown, scrollToBottom]);

  const latestMarkdownTitle =
    displayedMarkdown.length > 0 ? displayedMarkdown[displayedMarkdown.length - 1].title : '';
  const mainPanelTitle = latestMarkdownTitle || selectedDeckTitle || 'Presentation';
  const showMarkdownPanel = displayedMarkdown.length > 0;

  const showPresenterButton = ENABLE_PRESENTER_VIEW && hasPresenterContent;

  return (
    <div className="flex h-screen w-full overflow-hidden">
      <main className="flex min-w-0 flex-1 flex-col border-r border-border">
        <div className="shrink-0 border-b border-border px-6 py-4">
          <h2 className="min-w-0 truncate text-xl font-semibold">{mainPanelTitle}</h2>
        </div>

        <div ref={scrollContainerRef} className="flex-1 overflow-y-auto px-6 py-6">
          {showMarkdownPanel ? (
            <div className="flex w-full min-w-0 flex-col gap-8">
              {displayedMarkdown.map((document) => (
                <div key={document.key}>
                  <MarkdownDocumentPanel document={document} />
                </div>
              ))}
            </div>
          ) : displayedSlides.length > 0 ? (
            <div className="flex w-full min-w-0 flex-col gap-8">
              {displayedSlides.map((slide, index) => (
                <div key={slide.key}>
                  <SlideBlock
                    slide={slide}
                    onImageLoad={
                      index === displayedSlides.length - 1 ? scrollToBottom : undefined
                    }
                  />
                </div>
              ))}
            </div>
          ) : (
            <div className="flex h-full min-h-[240px] flex-col items-center justify-center gap-2 text-center text-muted-foreground text-sm">
              <p>{statusMessage}</p>
              <p>Content will appear here as the agent presents it.</p>
            </div>
          )}
        </div>
      </main>

      <aside className="flex w-[min(100%,22rem)] shrink-0 flex-col bg-muted/30">
        <div className="shrink-0 border-b border-border px-4 py-4">
          <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">
            Session
          </p>
          <p className="mt-1 text-sm capitalize text-foreground">{state}</p>
        </div>

        <div className="flex flex-1 flex-col gap-4 overflow-y-auto px-4 py-4">
          <div className="flex justify-center rounded-lg border border-border bg-card px-4 py-6">
            <AgentAudioVisualizerBar
              size="lg"
              state={state}
              barCount={7}
              audioTrack={audioTrack}
            />
          </div>
        </div>

        <div className="mt-auto shrink-0 border-t border-border px-4 py-4 flex flex-col items-stretch gap-3">
          {showPresenterButton ? (
            <Button type="button" variant="outline" onClick={openPresenterView}>
              Presenter View
            </Button>
          ) : null}
          <StartAudioButton label="Enable Audio Playback" />
          <AgentControlBar
            isConnected={isConnected}
            onDisconnect={() => void end()}
            controls={{
              microphone: true,
              leave: true,
              camera: false,
              screenShare: false,
              chat: false,
            }}
          />
        </div>
      </aside>
    </div>
  );
}

function SessionShell() {
  const { isConnected, start, connectionState } = useSessionContext();
  const [isStarting, setIsStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleStart = async () => {
    setIsStarting(true);
    setError(null);
    try {
      await start({
        tracks: { microphone: { enabled: true } },
      });
    } catch (err) {
      console.error('[session] start failed', err);
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setIsStarting(false);
    }
  };

  if (!isConnected) {
    return (
      <WelcomeScreen
        onStart={() => void handleStart()}
        isStarting={isStarting || connectionState === ConnectionState.Connecting}
        error={error}
        roomName={FIXED_ROOM_NAME}
      />
    );
  }

  return <SessionPanel />;
}

function App() {
  const session = useSession(tokenSource, { agentName: AGENT_NAME });

  return (
    <AgentSessionProvider session={session}>
      <SessionShell />
    </AgentSessionProvider>
  );
}

export default App;