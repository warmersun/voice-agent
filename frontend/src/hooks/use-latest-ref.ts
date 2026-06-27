import { useLayoutEffect, useRef } from 'react';

/** Keep a ref synced to the latest value without assigning during render. */
export function useLatestRef<T>(value: T) {
  const ref = useRef(value);
  useLayoutEffect(() => {
    ref.current = value;
  });
  return ref;
}
