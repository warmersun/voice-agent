import { useEffect, useMemo, useRef, useState } from 'react';
import { type AgentState } from '@livekit/components-react';

function generateConnectingSequenceBar(columns: number): number[][] {
  const seq = [];

  for (let x = 0; x < columns; x += 1) {
    seq.push([x, columns - 1 - x]);
  }

  return seq;
}

function generateListeningSequenceBar(columns: number): number[][] {
  const center = Math.floor(columns / 2);
  const noIndex = -1;

  return [[center], [noIndex]];
}

export function useAgentAudioVisualizerBarAnimator(
  state: AgentState | undefined,
  columns: number,
  interval: number,
): number[] {
  const sequence = useMemo(() => {
    if (state === 'thinking' || state === 'listening') {
      return generateListeningSequenceBar(columns);
    }
    if (state === 'connecting' || state === 'initializing') {
      return generateConnectingSequenceBar(columns);
    }
    if (state === undefined || state === 'speaking') {
      return [Array.from({ length: columns }, (_, idx) => idx)];
    }
    return [[]];
  }, [state, columns]);

  const seqKey = useMemo(
    () => `${state ?? 'none'}:${columns}:${sequence.length}`,
    [state, columns, sequence.length],
  );

  const [anim, setAnim] = useState({ seqKey: '', index: 0 });
  const animationFrameId = useRef<number | null>(null);

  useEffect(() => {
    let startTime = performance.now();

    const animate = (time: DOMHighResTimeStamp) => {
      const timeElapsed = time - startTime;

      if (timeElapsed >= interval) {
        setAnim((prev) => {
          const index =
            prev.seqKey === seqKey
              ? (prev.index + 1) % Math.max(sequence.length, 1)
              : 0;
          return { seqKey, index };
        });
        startTime = time;
      }

      animationFrameId.current = requestAnimationFrame(animate);
    };

    animationFrameId.current = requestAnimationFrame(animate);

    return () => {
      if (animationFrameId.current !== null) {
        cancelAnimationFrame(animationFrameId.current);
      }
    };
  }, [interval, seqKey, sequence.length]);

  const index = anim.seqKey === seqKey ? anim.index : 0;
  return sequence[index % Math.max(sequence.length, 1)] ?? [];
}
