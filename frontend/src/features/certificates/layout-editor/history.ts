"use client";

import { useCallback, useRef, useState } from "react";

/**
 * Undo/redo for the editor's document.
 *
 * - `commit(next)` records a step.
 * - `commit(next, key)` merges into the previous step when the key repeats
 *   within a second, so typing in a field or nudging with the arrow keys is one
 *   undo step, not one per keystroke.
 * - `preview(next, before)` shows a value without recording it (a drag in
 *   progress). `before` is the value when the drag started; the drag ends with
 *   a `commit`, which records the whole drag as one step.
 *
 * Refs are only touched outside state updaters, which React may run twice.
 */
export function useHistory<T>(initial: T, limit = 100) {
  const [state, setState] = useState<{ past: T[]; present: T; future: T[] }>({
    past: [],
    present: initial,
    future: [],
  });
  const lastKey = useRef<{ key: string; at: number } | null>(null);
  const dragBase = useRef<T | null>(null);

  const commit = useCallback(
    (next: T, key?: string) => {
      const now = Date.now();
      const base = dragBase.current;
      dragBase.current = null;
      const merge = base === null && !!key && lastKey.current?.key === key && now - lastKey.current.at < 1000;
      lastKey.current = key ? { key, at: now } : null;
      setState((s) =>
        merge
          ? { past: s.past, present: next, future: [] }
          : { past: [...s.past, base ?? s.present].slice(-limit), present: next, future: [] }
      );
    },
    [limit]
  );

  const preview = useCallback((next: T, before: T) => {
    if (dragBase.current === null) dragBase.current = before;
    setState((s) => ({ ...s, present: next }));
  }, []);

  /** Abandon a drag in progress and put the value back. */
  const cancelPreview = useCallback(() => {
    const base = dragBase.current;
    dragBase.current = null;
    if (base !== null) setState((s) => ({ ...s, present: base }));
  }, []);

  const undo = useCallback(() => {
    lastKey.current = null;
    setState((s) => {
      if (s.past.length === 0) return s;
      const previous = s.past[s.past.length - 1];
      return { past: s.past.slice(0, -1), present: previous, future: [s.present, ...s.future] };
    });
  }, []);

  const redo = useCallback(() => {
    lastKey.current = null;
    setState((s) => {
      if (s.future.length === 0) return s;
      const [next, ...rest] = s.future;
      return { past: [...s.past, s.present], present: next, future: rest };
    });
  }, []);

  /** Start over from a new value with no undo history (after loading). */
  const reset = useCallback((value: T) => {
    lastKey.current = null;
    dragBase.current = null;
    setState({ past: [], present: value, future: [] });
  }, []);

  return {
    value: state.present,
    commit,
    preview,
    cancelPreview,
    undo,
    redo,
    reset,
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
  };
}
