import React, { useState, useMemo, useRef } from 'react';
import { Play, Sparkles, CheckCircle, GripVertical, Trash2, ArrowRight, Mic, Music, X, Zap, Crop } from 'lucide-react';

export const TimelineEditor = ({
    timeline, onUpdateTimeline, onRender, onAutoSort, onClose, maxDuration,
    silenceMode, setSilenceMode, beatSyncMode, setBeatSyncMode,
    cropFit, setCropFit, audioFile, setAudioFile, toggles, setToggles
}) => {
    const [selectedIndex, setSelectedIndex] = useState(null);
    const [timelineKey, setTimelineKey] = useState(Date.now()); // Force re-render
    const fileInputRef = useRef(null);

    const handleAudioUpload = (e) => {
        const file = e.target.files[0];
        if (file) {
            setAudioFile(file);
        }
    };

    // Map model intents to roles (matches backend MODEL_INTENT_TO_ROLE)
    const getRole = (item) => {
        if (!item.intent_scores || Object.keys(item.intent_scores).length === 0) return 'PROCESS';
        const intent = Object.keys(item.intent_scores).reduce((a, b) => item.intent_scores[a] > item.intent_scores[b] ? a : b);
        // Model intents: intro, establishing, cooking, plated, atmosphere, end
        if (intent === 'intro') return 'INTRO';
        if (intent === 'establishing') return 'ESTABLISHING';
        if (intent === 'plated') return 'HERO';
        if (intent === 'end') return 'END';
        if (intent === 'cooking' || intent === 'atmosphere') return 'PROCESS';
        return 'PROCESS';
    };

    // Live AI Filter Logic (Mirroring Backend "Iterative Solver") - computed directly
    // SIMPLIFIED: Trust the backend order and tags.
    const displayTimeline = timeline || [];

    const handleKeyDown = (e) => {
        if (selectedIndex === null || displayTimeline.length === 0) return;
        if (displayTimeline.length !== timeline.length) return; // Don't allow reordering when filtering

        const newTimeline = [...timeline];
        let newIndex = selectedIndex;

        if (e.key === 'ArrowLeft' && selectedIndex > 0) {
            // Swap with previous item
            newIndex = selectedIndex - 1;
            [newTimeline[selectedIndex], newTimeline[newIndex]] = [newTimeline[newIndex], newTimeline[selectedIndex]];
        } else if (e.key === 'ArrowRight' && selectedIndex < timeline.length - 1) {
            // Swap with next item
            newIndex = selectedIndex + 1;
            [newTimeline[selectedIndex], newTimeline[newIndex]] = [newTimeline[newIndex], newTimeline[selectedIndex]];
        } else {
            return; // Exit if not arrow keys or at boundaries
        }

        setSelectedIndex(newIndex);
        onUpdateTimeline(newTimeline);
        setTimelineKey(Date.now()); // Force re-render
    };

    // Add keyboard event listener
    React.useEffect(() => {
        window.addEventListener('keydown', handleKeyDown);
        return () => window.removeEventListener('keydown', handleKeyDown);
    }, [selectedIndex, timeline, displayTimeline]);

    const handleClipClick = (index) => {
        if (displayTimeline.length === timeline.length) {
            setSelectedIndex(index === selectedIndex ? null : index);
        }
    };

    const removeClip = (shotToRemove) => {
        // Remove from REAL timeline
        const newTimeline = timeline.filter(s => s !== shotToRemove);
        onUpdateTimeline(newTimeline);
    };

    const currentTotalDuration = displayTimeline.reduce((acc, curr) => acc + (curr.end - curr.start), 0);

    return (
        <div className="fixed bottom-0 left-0 right-0 bg-zinc-950/80 backdrop-blur-xl border-t border-zinc-800/50 px-4 py-1 shadow-[0_-10px_40px_rgba(0,0,0,0.5)] z-50">
            <div className="flex items-center gap-6">
                {/* Main Timeline Content */}
                <div className="flex-1 min-w-0 flex flex-col">
                    {/* Mini Header / Info */}
                    <div className="flex items-center justify-between gap-2 mb-0.5">
                        <span className="text-zinc-500 text-[9px] font-bold uppercase tracking-widest bg-zinc-900/50 px-1.5 py-0 rounded">
                            {displayTimeline.length} clips • {currentTotalDuration.toFixed(1)}s
                        </span>
                        {displayTimeline.length === timeline.length && (
                            <span className="text-zinc-600 text-[8px] italic">
                                Click clip → use ← → arrows to reorder
                            </span>
                        )}
                        <button
                            onClick={onClose}
                            className="text-[9px] font-black uppercase tracking-widest text-zinc-600 hover:text-zinc-300 transition-colors px-2 py-0.5 hover:bg-zinc-900/50 rounded"
                        >
                            Clear All
                        </button>
                    </div>

                    {/* Shots Scroll Area */}
                    <div key={timelineKey} className="flex gap-1 overflow-x-auto custom-scrollbar-h h-[94px] items-start pt-0 px-0.5 pb-2 select-none">
                        {(() => {
                            // Group contiguous clips by source
                            const groups = [];
                            if (displayTimeline.length > 0) {
                                let current = { source: displayTimeline[0].source, clips: [displayTimeline[0]], startIndex: 0 };
                                for (let i = 1; i < displayTimeline.length; i++) {
                                    const clip = displayTimeline[i];
                                    if (clip.source === current.source) {
                                        current.clips.push(clip);
                                    } else {
                                        groups.push(current);
                                        current = { source: clip.source, clips: [clip], startIndex: i };
                                    }
                                }
                                groups.push(current);
                            }

                            return groups.map((group, gIdx) => {
                                const styles = {
                                    'hook_mode': 'border-amber-500/60 bg-amber-500/5',
                                    'intro_mode': 'border-emerald-500/60 bg-emerald-500/5',
                                    'highlight_mode': 'border-rose-500/60 bg-rose-500/5',
                                    'main_mode': 'border-zinc-200/60 bg-zinc-100/5', // White for Main
                                    'raw_mode': 'border-zinc-600/60 bg-zinc-800/5',  // Gray for Raw
                                    'story_mode': 'border-indigo-500/40 bg-indigo-500/5',
                                    'time_mode': 'border-blue-500/40 bg-blue-500/5'
                                };
                                const groupClass = styles[group.source] || 'border-zinc-800 bg-zinc-900/30';

                                return (
                                    <div key={gIdx} className={`flex gap-0.5 px-1 py-0.5 border-2 rounded-lg ${groupClass} flex-shrink-0 relative transition-all items-center`}>
                                        <div className="absolute top-0 left-0 px-1 py-0.5 bg-black/60 text-[8px] uppercase font-bold text-zinc-300 tracking-wider rounded-br z-20 backdrop-blur-sm">
                                            {group.source ? group.source.replace('_mode', '') : 'Clip'}
                                        </div>

                                        {group.clips.map((shot, cIdx) => {
                                            const index = group.startIndex + cIdx;
                                            const isSelected = selectedIndex === index;
                                            const canSelect = displayTimeline.length === timeline.length;

                                            // No individual border.
                                            // Selection uses Ring.
                                            return (
                                                <div
                                                    key={index}
                                                    onClick={() => canSelect && handleClipClick(index)}
                                                    className={`relative flex-shrink-0 w-20 h-[72px] bg-zinc-900 rounded-sm overflow-hidden transition-all duration-200 
                                                        ${canSelect ? 'cursor-pointer hover:brightness-110' : 'cursor-default'}
                                                        ${isSelected ? 'ring-2 ring-blue-500 z-10 shadow-md' : ''}
                                                    `}
                                                >
                                                    <img
                                                        src={`/api/scene_thumbnail/${encodeURIComponent(shot.video_path || shot.filename)}?start=${shot.start}`}
                                                        alt=""
                                                        className="w-full h-full object-cover opacity-80 group-hover:opacity-100"
                                                    />
                                                    <span className="absolute bottom-0 right-0 text-[8px] font-mono text-zinc-300 bg-black/60 px-1 rounded-tl">
                                                        {(shot.end - shot.start).toFixed(1)}s
                                                    </span>

                                                    {/* Remove Button (Hover only) */}
                                                    <button
                                                        onClick={(e) => { e.stopPropagation(); removeClip(shot); }}
                                                        className="absolute top-0.5 right-0.5 z-20 opacity-0 hover:opacity-100 bg-red-500/80 text-white p-0.5 rounded backdrop-blur transition"
                                                    >
                                                        <Trash2 className="w-2.5 h-2.5" />
                                                    </button>
                                                </div>
                                            )
                                        })}
                                    </div>
                                )
                            });
                        })()}

                        {displayTimeline.length === 0 && (
                            <div className="w-full h-[72px] text-center text-zinc-600 flex items-center justify-center border border-dashed border-zinc-800 rounded bg-zinc-900/30">
                                <span className="text-xs">Timeline Empty {maxDuration && maxDuration < 10 && "(Try increasing duration)"}</span>
                            </div>
                        )}
                    </div>
                </div>

                {/* Right: Vertical Controls */}
                <div className="flex flex-col gap-1 shrink-0 border-l border-zinc-800/80 pl-4 py-1 max-h-[120px] overflow-y-auto no-scrollbar pr-1">
                    {/* Audio Controls Row */}
                    <div className="flex gap-1 mb-1">
                        {/* Silence Mode Toggle - Cycles: off → mute_all → remove_silent → off */}
                        <button
                            onClick={() => {
                                const modes = ['off', 'mute_all', 'remove_silent'];
                                const currentIdx = modes.indexOf(silenceMode || 'off');
                                const nextMode = modes[(currentIdx + 1) % modes.length];
                                setSilenceMode(nextMode);
                            }}
                            className={`text-[8px] font-bold uppercase tracking-tight px-2 py-1.5 rounded flex items-center gap-1.5 transition border ${silenceMode === 'mute_all' ? 'bg-red-500/20 text-red-400 border-red-500/30' :
                                silenceMode === 'remove_silent' ? 'bg-orange-500/20 text-orange-400 border-orange-500/30' :
                                    'bg-zinc-900 border-zinc-800 text-zinc-500 hover:text-zinc-300'
                                }`}
                            title="Silence: Off = keep audio | Mute = no audio | Cut = remove silent parts"
                        >
                            <Mic className="w-2.5 h-2.5" />
                            {silenceMode === 'mute_all' ? 'Mute' : silenceMode === 'remove_silent' ? 'Cut' : 'Audio'}
                        </button>

                        {/* Music Upload */}
                        <div className="relative">
                            <input
                                type="file"
                                accept="audio/*"
                                className="hidden"
                                ref={fileInputRef}
                                onChange={handleAudioUpload}
                            />
                            <button
                                onClick={() => audioFile ? setAudioFile(null) : fileInputRef.current.click()}
                                className={`text-[8px] font-bold uppercase tracking-tight px-2 py-1.5 rounded flex items-center gap-1.5 transition border ${audioFile
                                    ? 'bg-blue-500/20 text-blue-400 border-blue-500/30'
                                    : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                                    }`}
                                title="Add background music (replaces original audio with fade in/out)"
                            >
                                <Music className={`w-2.5 h-2.5 ${audioFile ? 'fill-current' : ''}`} />
                                <span className="truncate max-w-[40px]">{audioFile ? audioFile.name.slice(0, 6) : 'Music'}</span>
                            </button>
                        </div>
                    </div>

                    {/* Beat Sync & Crop Fit Row */}
                    <div className="flex gap-1 mb-1">
                        {/* Beat Sync Mode Toggle - Cycles: off → shake → scene_cut → off */}
                        <button
                            onClick={() => {
                                const modes = ['off', 'shake', 'scene_cut'];
                                const currentIdx = modes.indexOf(beatSyncMode || 'off');
                                const nextMode = modes[(currentIdx + 1) % modes.length];
                                setBeatSyncMode(nextMode);
                            }}
                            className={`text-[8px] font-bold uppercase tracking-tight px-2 py-1.5 rounded flex items-center gap-1.5 transition border ${beatSyncMode === 'shake' ? 'bg-purple-500/20 text-purple-400 border-purple-500/30' :
                                beatSyncMode === 'scene_cut' ? 'bg-pink-500/20 text-pink-400 border-pink-500/30' :
                                    'bg-zinc-900 border-zinc-800 text-zinc-600 hover:text-zinc-400'
                                }`}
                            title="Beat Sync: Off | Shake = screen shake on beats | Cut = scene switch on beats"
                        >
                            <Zap className="w-2.5 h-2.5" />
                            {beatSyncMode === 'shake' ? 'Shake' : beatSyncMode === 'scene_cut' ? 'Beat Cut' : 'Beat'}
                        </button>

                        {/* Crop Fit Toggle */}
                        <button
                            onClick={() => setCropFit(!cropFit)}
                            className={`text-[8px] font-bold uppercase tracking-tight px-2 py-1.5 rounded flex items-center gap-1.5 transition border ${cropFit
                                ? 'bg-cyan-500/20 text-cyan-400 border-cyan-500/30'
                                : 'bg-zinc-900 border-zinc-800 text-zinc-600 hover:text-zinc-400'
                                }`}
                            title="Crop Fit: ON = fill frame (crop) | OFF = fit frame (letterbox)"
                        >
                            <Crop className="w-2.5 h-2.5" />
                            {cropFit ? 'Fill' : 'Fit'}
                        </button>
                    </div>

                    <button
                        onClick={onAutoSort}
                        disabled={!timeline || timeline.length === 0}
                        className="text-[8px] font-black uppercase tracking-widest bg-zinc-100 text-black px-2 py-1 rounded hover:bg-white flex items-center justify-center gap-1 transition mt-1 shadow-sm active:scale-95 disabled:opacity-30 disabled:cursor-not-allowed disabled:grayscale"
                        title="Reorder timeline by narrative flow (INTRO → PROCESS → HERO → END)"
                    >
                        <Sparkles className="w-2.5 h-2.5" /> Optimize Flow
                    </button>
                </div>
            </div>
        </div>
    );
};
