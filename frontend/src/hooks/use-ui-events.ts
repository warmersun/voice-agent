import { useEffect } from 'react';
import { RoomEvent, type Room } from 'livekit-client';
import { useLatestRef } from '@/hooks/use-latest-ref';

export interface UiEvent {
  event_id: string;
  timestamp: string;
  session_id?: string;
  type: string;
  payload: Record<string, unknown>;
}

export function useUiEvents(room: Room | undefined, onEvent: (event: UiEvent) => void) {
  const onEventRef = useLatestRef(onEvent);

  useEffect(() => {
    if (!room) return;

    const handleData = (
      payload: Uint8Array,
      _participant?: unknown,
      _kind?: unknown,
      topic?: string
    ) => {
      if (topic !== 'ui.event') return;

      try {
        const parsed = JSON.parse(new TextDecoder().decode(payload)) as UiEvent;
        if (!parsed?.type || !parsed.payload) return;
        onEventRef.current(parsed);
      } catch (err) {
        console.error('[ui] failed to parse ui.event', err);
      }
    };

    room.on(RoomEvent.DataReceived, handleData);
    return () => {
      room.off(RoomEvent.DataReceived, handleData);
    };
  }, [room]);
}
