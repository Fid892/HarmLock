import React from 'react';
import { Play } from 'lucide-react';
import type { DetectedVideo } from '../types/harmlock';

interface VideoThumbnailProps {
  title: string;
  channelName: string;
  duration?: string;
  theme?: DetectedVideo['thumbnailTheme'];
  size?: 'sm' | 'md';
}

const THEME_CLASSES: Record<DetectedVideo['thumbnailTheme'], string> = {
  navy: 'from-[#0D1A33] via-[#132547] to-[#1D3564]',
  slate: 'from-[#161F33] via-[#1E2B45] to-[#2B3D60]',
  cobalt: 'from-[#121D42] via-[#1B2F6E] to-[#27469C]',
  crimson: 'from-[#2A0E1B] via-[#4A1426] to-[#741B2F]',
  amber: 'from-[#2D1B0D] via-[#4C2C12] to-[#784316]',
  teal: 'from-[#092429] via-[#0F3A42] to-[#16535E]',
};

export const VideoThumbnail: React.FC<VideoThumbnailProps> = ({
  title,
  channelName,
  duration = '12:34',
  theme = 'navy',
  size = 'sm',
}) => {
  const isSmall = size === 'sm';
  return (
    <div
      className={`relative overflow-hidden rounded-lg bg-gradient-to-br ${THEME_CLASSES[theme]} border border-white/15 shrink-0 flex flex-col justify-between ${
        isSmall ? 'w-32 h-[72px] p-1.5' : 'w-full aspect-video p-3'
      }`}
    >
      <div className="flex items-center justify-between gap-1">
        <span className="rounded bg-black/50 px-1.5 py-0.5 text-[9.5px] font-medium text-slate-200 truncate max-w-[85%]">
          {channelName}
        </span>
      </div>

      <div className="flex items-end justify-between gap-1.5">
        <div
          className={`flex items-center justify-center rounded-full bg-white/15 border border-white/30 text-white backdrop-blur-xs ${
            isSmall ? 'w-6 h-6' : 'w-9 h-9'
          }`}
        >
          <Play className={isSmall ? 'w-3 h-3 fill-white ml-0.5' : 'w-4 h-4 fill-white ml-0.5'} />
        </div>
        {!isSmall && (
          <p className="text-[11px] font-medium text-white/90 line-clamp-2 leading-snug flex-1 mx-1">
            {title}
          </p>
        )}
        <span className="rounded bg-black/75 px-1.5 py-0.5 text-[10px] font-semibold text-white tabular-nums">
          {duration}
        </span>
      </div>
    </div>
  );
};
