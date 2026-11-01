import React, { useEffect } from 'react';
import { Span } from '../../types/span';
import { useReplayStore, PlaybackSpeed, isReplayedRun } from '../../state/replayStore';
import {
  Play,
  Pause,
  SkipBack,
  SkipForward,
  RotateCcw,
  FastForward,
  Film,
} from 'lucide-react';

interface PlaybackControlsProps {
  spans: Span[];
  activeRunId?: string | null;
}

export const PlaybackControls: React.FC<PlaybackControlsProps> = ({
  spans,
  activeRunId,
}) => {
  const {
    cursorIndex,
    isPlaying,
    speed,
    totalSpans,
    setTotalSpans,
    setCursorIndex,
    stepForward,
    stepBackward,
    togglePlay,
    setSpeed,
    resetToStart,
    jumpToEnd,
  } = useReplayStore();

  const isReplayed = isReplayedRun(spans, activeRunId);

  // Synchronize total spans count whenever spans change
  useEffect(() => {
    setTotalSpans(spans.length);
  }, [spans.length, setTotalSpans]);

  // Video-player interval timer for deterministic playback
  useEffect(() => {
    if (!isPlaying || totalSpans <= 0) return;

    const intervalMs = Math.max(50, Math.round(1000 / speed));
    const timer = setInterval(() => {
      const current = useReplayStore.getState().cursorIndex;
      const total = useReplayStore.getState().totalSpans;

      if (current < total) {
        useReplayStore.getState().stepForward();
      } else {
        useReplayStore.getState().pause();
      }
    }, intervalMs);

    return () => clearInterval(timer);
  }, [isPlaying, speed, totalSpans]);

  if (totalSpans === 0) {
    return null;
  }

  const progressPercent = totalSpans > 0 ? Math.round((cursorIndex / totalSpans) * 100) : 0;
  const currentSpan = spans[cursorIndex - 1];

  const handleSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const val = parseInt(e.target.value, 10);
    if (!isNaN(val)) {
      setCursorIndex(val);
    }
  };

  const speedOptions: PlaybackSpeed[] = [1, 2, 5];

  return (
    <div className="playback-controls-bar" role="region" aria-label="Run Playback Controls">
      <div className="playback-controls-left">
        {/* Replay indicator badge */}
        {isReplayed ? (
          <div className="playback-badge replayed" title="Replayed run from recording">
            <Film size={12} />
            <span>REPLAY</span>
          </div>
        ) : (
          <div className="playback-badge recorded" title="Playback recorded telemetry">
            <Film size={12} />
            <span>RECORDING</span>
          </div>
        )}

        {/* Playback Action Buttons */}
        <div className="playback-btn-group">
          {/* Rewind / Reset to Start */}
          <button
            type="button"
            className="playback-btn"
            onClick={resetToStart}
            disabled={cursorIndex <= 1 && !isPlaying}
            title="Rewind to beginning (Span 1)"
            aria-label="Rewind to start"
          >
            <RotateCcw size={13} />
          </button>

          {/* Step Backward */}
          <button
            type="button"
            className="playback-btn"
            onClick={stepBackward}
            disabled={cursorIndex <= 1}
            title="Step backward one span"
            aria-label="Step backward"
          >
            <SkipBack size={13} />
          </button>

          {/* Play / Pause Toggle */}
          <button
            type="button"
            className={`playback-btn playback-play-btn ${isPlaying ? 'active' : ''}`}
            onClick={togglePlay}
            title={isPlaying ? 'Pause playback' : cursorIndex >= totalSpans ? 'Replay from start' : 'Play run'}
            aria-label={isPlaying ? 'Pause' : 'Play'}
          >
            {isPlaying ? <Pause size={14} /> : <Play size={14} style={{ marginLeft: 1 }} />}
          </button>

          {/* Step Forward */}
          <button
            type="button"
            className="playback-btn"
            onClick={stepForward}
            disabled={cursorIndex >= totalSpans}
            title="Step forward one span"
            aria-label="Step forward"
          >
            <SkipForward size={13} />
          </button>

          {/* Jump to End */}
          <button
            type="button"
            className="playback-btn"
            onClick={jumpToEnd}
            disabled={cursorIndex >= totalSpans}
            title="Jump to latest span (100%)"
            aria-label="Jump to end"
          >
            <FastForward size={13} />
          </button>
        </div>
      </div>

      {/* Center Scrub Slider & Current Span Metadata */}
      <div className="playback-controls-center">
        <div className="playback-slider-wrapper">
          <input
            type="range"
            min={1}
            max={Math.max(totalSpans, 1)}
            value={cursorIndex}
            onChange={handleSliderChange}
            className="playback-scrub-slider"
            aria-label="Scrub playback position"
          />
        </div>

        <div className="playback-position-info">
          <span className="playback-frame-counter mono">
            {cursorIndex} / {totalSpans}
          </span>
          <span className="playback-percent-pill mono">{progressPercent}%</span>
          {currentSpan && (
            <span className="playback-current-span" title={`Span: ${currentSpan.name}`}>
              {currentSpan.name}
            </span>
          )}
        </div>
      </div>

      {/* Right Controls: Playback Speed Selector */}
      <div className="playback-controls-right">
        <div className="playback-speed-group" role="group" aria-label="Playback Speed">
          {speedOptions.map((s) => (
            <button
              key={s}
              type="button"
              className={`playback-speed-btn ${speed === s ? 'active' : ''}`}
              onClick={() => setSpeed(s)}
              title={`Set playback speed to ${s}x`}
              aria-pressed={speed === s}
            >
              {s}x
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
