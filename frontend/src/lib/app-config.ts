export const APP_TITLE =
  import.meta.env.VITE_APP_TITLE?.trim() || 'Grok Voice Agent';

export const APP_TAGLINE =
  import.meta.env.VITE_APP_TAGLINE?.trim() ||
  'Real-time voice assistant powered by Grok';

export const ENABLE_PRESENTER_VIEW =
  import.meta.env.VITE_ENABLE_PRESENTER_VIEW !== 'false';

export function resolveFixedRoomName(): string | undefined {
  const fromQuery = new URLSearchParams(window.location.search).get('room')?.trim();
  if (fromQuery) return fromQuery;
  const fromEnv =
    import.meta.env.VITE_FIXED_ROOM_NAME?.trim() ||
    import.meta.env.VITE_KANBAN_OPS_ROOM_NAME?.trim();
  return fromEnv || undefined;
}

export const FIXED_ROOM_NAME = resolveFixedRoomName();