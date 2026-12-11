"use client";

import { useCallback, useEffect, useRef, useState } from "react";

export interface ClipPlayer {
  playingId: string | null;
  play: (id: string, start: number, end: number) => void;
  stop: () => void;
  toggle: (id: string, start: number, end: number) => void;
}

/** One shared <audio> element that plays exact [start, end] windows of `src`. */
export function useClipPlayer(src: string | null): ClipPlayer {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const endRef = useRef(0);
  const rafRef = useRef<number | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);

  const stop = useCallback(() => {
    if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    rafRef.current = null;
    audioRef.current?.pause();
    setPlayingId(null);
  }, []);

  useEffect(() => {
    if (!src) return;
    const audio = new Audio(src);
    audio.preload = "auto";
    // timeupdate fires only ~4x/s; the rAF loop below gives frame-accurate stops.
    const onTime = () => {
      if (audio.currentTime >= endRef.current) stop();
    };
    const onEnded = () => stop();
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("ended", onEnded);
    audioRef.current = audio;
    return () => {
      audio.pause();
      audio.removeEventListener("timeupdate", onTime);
      audio.removeEventListener("ended", onEnded);
      audio.removeAttribute("src");
      audio.load();
      audioRef.current = null;
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
    };
  }, [src, stop]);

  const play = useCallback(
    (id: string, start: number, end: number) => {
      const audio = audioRef.current;
      if (!audio) return;
      if (rafRef.current !== null) cancelAnimationFrame(rafRef.current);
      endRef.current = end;
      audio.currentTime = start;
      setPlayingId(id);
      const tick = () => {
        if (audio.currentTime >= endRef.current) {
          stop();
          return;
        }
        rafRef.current = requestAnimationFrame(tick);
      };
      audio
        .play()
        .then(() => {
          rafRef.current = requestAnimationFrame(tick);
        })
        .catch(() => setPlayingId(null));
    },
    [stop],
  );

  const toggle = useCallback(
    (id: string, start: number, end: number) => {
      if (playingId === id) stop();
      else play(id, start, end);
    },
    [playingId, play, stop],
  );

  return { playingId, play, stop, toggle };
}
