import React from 'react';
import { Scissors, Clock, Sparkles, Zap, FastForward, Video as VideoIcon } from 'lucide-react';

export const DirectorControls = ({
    toggles,
    setToggles,
    duration,
    setDuration,
    maxDuration,
    aspectRatio,
    setAspectRatio,
    threshold,
    setThreshold,
    aestheticScore,
    setAestheticScore,
    category,
    setCategory
}) => {
    return (
        <div className="px-6 py-4 flex flex-col md:flex-row md:items-center justify-between border-b border-zinc-900/50 bg-zinc-950/30 gap-4 shrink-0 transition-all">
            <div className="flex items-center gap-6">
                <h2 className="text-sm font-bold flex items-center gap-2 text-zinc-300">
                    <Scissors className="w-4 h-4" /> Curator Controls
                </h2>
            </div>

            {/* UI Updated: Category moved to Header */}
            <div className="flex bg-zinc-900/80 p-0 rounded-lg gap-1 items-center backdrop-blur-sm mr-2" />

            {/* Toggles Group */}
            <div className="flex gap-2">
                <div className="flex bg-zinc-900/80 p-1 rounded-lg border border-zinc-800/50 gap-1 items-center backdrop-blur-sm">
                    {/* Duration Slider */}
                    <div className="flex items-center gap-3 px-3 border-r border-zinc-800 mr-1">
                        <Clock className="w-3.5 h-3.5 text-zinc-500" />
                        <input
                            type="range"
                            min="5"
                            max={maxDuration || 60}
                            step="1"
                            value={duration}
                            onChange={(e) => setDuration(parseInt(e.target.value))}
                            className="w-24 h-1 bg-zinc-700 rounded-lg appearance-none cursor-pointer accent-indigo-500 hover:accent-indigo-400"
                        />
                        <span className="text-[10px] font-bold text-zinc-400 w-12 text-right">{duration}s</span>
                    </div>

                    {/* Sensitivity Slider (Clipping Threshold) */}
                    <div className="flex items-center gap-3 px-3 border-r border-zinc-800 mr-1" title="Clipping Threshold (Sensitivity)">
                        <Zap className="w-3.5 h-3.5 text-zinc-500" />
                        <input
                            type="range"
                            min="0.0"
                            max="1.0"
                            step="0.1"
                            value={threshold}
                            onChange={(e) => setThreshold(parseFloat(e.target.value))}
                            className="w-16 h-1 bg-zinc-700 rounded-lg appearance-none cursor-pointer accent-teal-500 hover:accent-teal-400"
                        />
                        <span className="text-[10px] font-bold text-zinc-400 w-8 text-right">{threshold}</span>
                    </div>

                    {/* Quality Slider (Aesthetic Score) */}
                    <div className="flex items-center gap-3 px-3 border-r border-zinc-800 mr-1" title="Minimum Aesthetic Score">
                        <Sparkles className="w-3.5 h-3.5 text-zinc-500" />
                        <input
                            type="range"
                            min="3.0"
                            max="8.0"
                            step="0.1"
                            value={aestheticScore}
                            onChange={(e) => setAestheticScore(parseFloat(e.target.value))}
                            className="w-16 h-1 bg-zinc-700 rounded-lg appearance-none cursor-pointer accent-fuchsia-500 hover:accent-fuchsia-400"
                        />
                        <span className="text-[10px] font-bold text-zinc-400 w-8 text-right">{aestheticScore}</span>
                    </div>

                    {/* Story & Filter Toggles moved to Header */}
                </div>

                {/* Aspect Ratio Selector */}
                <div className="flex items-center gap-1 bg-zinc-900/80 px-2 py-1 rounded-lg border border-zinc-800/50 backdrop-blur-sm ml-2">
                    <VideoIcon className="w-3 h-3 text-zinc-500 mr-1" />
                    {[
                        { id: '16:9', label: '16:9', tooltip: 'Standard' },
                        { id: '9:16', label: '9:16', tooltip: 'Vertical' },
                        { id: '1:1', label: '1:1', tooltip: 'Square' }
                    ].map((ratio) => (
                        <button
                            key={ratio.id}
                            onClick={() => setAspectRatio(ratio.id)}
                            className={`px-2 py-1 rounded text-[9px] font-bold uppercase transition-all ${aspectRatio === ratio.id
                                ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/20'
                                : 'text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800'
                                }`}
                            title={ratio.tooltip}
                        >
                            {ratio.label}
                        </button>
                    ))}
                </div>
            </div>
        </div>
    );
};
