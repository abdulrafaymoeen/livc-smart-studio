import { useState, useEffect, useRef, useMemo } from 'react';
import { Film, Play, Scissors, RefreshCw, CheckCircle, Clock, ArrowRight, Sparkles, Zap, FastForward, Video as VideoIcon, Music, Wand2, Trash2, X } from 'lucide-react';
import { TimelineEditor } from './TimelineEditor';
import { Sidebar } from './components/Sidebar';
import { DirectorControls } from './components/DirectorControls';
import axios from 'axios';

// API Client
const api = axios.create({
    baseURL: '/api'
});

const VideoCard = ({ video, onAnalyze, onPlay }) => {
    const [imgError, setImgError] = useState(false);

    return (
        <div
            className="bg-zinc-900 border border-zinc-800 rounded-lg overflow-hidden transition hover:border-zinc-600 group cursor-pointer"
            onClick={() => onPlay(video)}
        >
            <div className="h-32 bg-zinc-800 flex items-center justify-center relative overflow-hidden">
                {!imgError ? (
                    <img
                        src={`/api/thumbnail/${video.filename}`}
                        alt={video.filename}
                        className="w-full h-full object-cover opacity-70 group-hover:opacity-100 transition-opacity"
                        onError={() => setImgError(true)}
                    />
                ) : (
                    <Film className="w-8 h-8 text-zinc-600" />
                )}

                {/* Status Badge */}
                <div className="absolute top-2 right-2">
                    {video.status === 'analyzed' ? (
                        <div className="bg-green-500/90 text-white text-[10px] font-bold px-2 py-0.5 rounded-full flex items-center gap-1 shadow-sm">
                            <CheckCircle className="w-3 h-3" /> READY
                        </div>
                    ) : (
                        <div className="bg-zinc-900/80 backdrop-blur text-zinc-400 text-[10px] font-bold px-2 py-0.5 rounded-full border border-zinc-700">
                            NEW
                        </div>
                    )}
                </div>

                {/* Play Overlay */}
                <div className="absolute inset-0 flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity bg-black/30 backdrop-blur-[1px]">
                    <Play className="w-8 h-8 text-white fill-white" />
                </div>
            </div>

            <div className="p-3">
                <h3 className="font-medium text-xs text-zinc-200 truncate" title={video.filename}>{video.filename}</h3>
                <div className="flex justify-between items-center mt-1">
                    <p className="text-[10px] text-zinc-500">{video.size_mb} MB</p>
                    {video.status === 'unprocessed' ? (
                        <button
                            onClick={(e) => {
                                e.stopPropagation();
                                onAnalyze(video.filename);
                            }}
                            className="text-[10px] bg-indigo-600 hover:bg-indigo-500 text-white px-3 py-1 rounded-full transition shadow-lg shadow-indigo-500/20"
                        >
                            Analyze
                        </button>
                    ) : (
                        <button
                            onClick={(e) => {
                                e.stopPropagation();
                                if (confirm("Re-analyze this video?")) onAnalyze(video.filename);
                            }}
                            className="text-[10px] text-zinc-600 hover:text-indigo-400 flex items-center gap-1 transition"
                            title="Force Re-analyze"
                        >
                            <RefreshCw className="w-3 h-3" /> Reanalyze
                        </button>
                    )}
                </div>
            </div>
        </div>
    )
};

function App() {
    const [activeProject, setActiveProject] = useState(null);
    const [videos, setVideos] = useState([]);
    const [analyzing, setAnalyzing] = useState(null);
    const [analysisStatus, setAnalysisStatus] = useState('');
    const [progress, setProgress] = useState(0);
    const [curating, setCurating] = useState(false);
    const [curatedVideo, setCuratedVideo] = useState(null);
    const [errorMsg, setErrorMsg] = useState(null);
    const [timeline, setTimeline] = useState([]);
    // Audio mode: "off" = keep original, "mute_all" = no audio, "remove_silent" = cut silent parts
    const [silenceMode, setSilenceMode] = useState('off');
    const [audioFile, setAudioFile] = useState(null); // User-uploaded background music
    // Beat sync: "off" = disabled, "shake" = screen shake, "scene_cut" = cut on beat
    const [beatSyncMode, setBeatSyncMode] = useState('off');
    // Crop fit: true = fill (crop), false = contain (letterbox)
    const [cropFit, setCropFit] = useState(true);

    // New Sliders
    const [threshold, setThreshold] = useState(0.5); // Clipping Threshold (0.0 - 1.0)
    // Derived minDuration: High Threshold (1.0) = High Sensitivity = Short Clips (0.5s)
    const minDuration = 5.0 - (threshold * 4.5);
    const [aestheticScore, setAestheticScore] = useState(4.0);
    const [duration, setDuration] = useState(60);
    const [maxDuration, setMaxDuration] = useState(120); // Default, updates from server
    const [isVertical, setIsVertical] = useState(false);
    const [viewMode, setViewMode] = useState('idle'); // 'idle', 'preview', 'result'
    const [style, setStyle] = useState('auto'); // 'auto', 'chronological', 'result_first', 'quick_intro'
    const [category, setCategory] = useState('General'); // New Category State
    const [aspectRatio, setAspectRatio] = useState('16:9'); // '16:9', '9:16', '1:1'
    const [toggles, setToggles] = useState({
        main_mode: false,    // New "Main" content
        hook_mode: false,
        hook_reuse: false,
        intro_mode: false,
        highlight_mode: false,
        story_mode: false,   // Default: Story OFF
        time_mode: true,     // Default: Time ON (Raw View)
        beat_sync: false
    });
    const [configLoaded, setConfigLoaded] = useState(false);

    // WebSocket for Progress
    const ws = useRef(null);
    const isBatchProcessing = useRef(false);

    const [serverStatus, setServerStatus] = useState('connecting'); // connecting, connected, error
    const [retryCount, setRetryCount] = useState(0);

    useEffect(() => {
        checkConnection();
    }, []);

    const checkConnection = async () => {
        try {
            // Simple ping to check if server is ready
            await api.get('/health');
            setServerStatus('connected');

            // Fetch active project
            try {
                const projRes = await api.get('/projects/active');
                if (projRes.data) {
                    setActiveProject(projRes.data);
                    // If project active, fetch videos
                    fetchVideos();
                    restoreTimelineState();
                }
            } catch (err) {
                console.warn("No active project or failed to fetch:", err);
            }

            connectWebSocket();
        } catch (e) {
            console.log("Server not ready, retrying...", e);
            setServerStatus('error'); // temporarily set error, but will retry
            setTimeout(() => {
                if (retryCount < 20) { // Retry for ~40-60 seconds
                    setServerStatus('connecting');
                    setRetryCount(prev => prev + 1);
                    checkConnection();
                } else {
                    setServerStatus('failed');
                }
            }, 3000);
        }
    };

    const handleSelectProject = async (path) => {
        try {
            // Try creating (which loads if exists)
            console.log("Selecting project:", path);
            const res = await api.post('/projects/create', { path });
            setActiveProject(res.data);

            // Reset state for new project
            setVideos([]);
            setTimeline([]);
            setCuratedVideo(null);
            setViewMode('idle');

            // Fetch videos for new project
            setTimeout(() => fetchVideos(), 500); // Small delay to let FS settle
        } catch (err) {
            console.error("Failed to select project:", err);
            alert("Failed to load project: " + (err.response?.data?.detail || err.message));
        }
    };

    const handleDeleteProject = async (path) => {
        if (!confirm("Remove the project's saved settings and analysis cache? Source videos and rendered files stay in their folders.")) return;
        try {
            await api.delete('/projects/delete', { data: { path, confirm: true } });
            if (activeProject?.source_path === path) {
                setActiveProject(null);
                setVideos([]);
            }
        } catch (err) {
            console.error(err);
            alert("Delete failed.");
        }
    };

    const restoreTimelineState = async () => {
        try {
            console.log("Restoring timeline state...");
            const res = await api.get('/timeline/restore');
            if (res.data && res.data.length > 0) {
                setTimeline(res.data);
                console.log(`Timeline restored with ${res.data.length} clips.`);
            }
        } catch (e) {
            console.error("Failed to restore timeline:", e);
        }
    };

    const connectWebSocket = () => {
        // Connect WS
        // In vite, /ws proxy handles port mismatch
        if (ws.current) return; // already connected

        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        // Use direct port 8000 for WS to avoid basic proxy issues if needed, or stick to proxy
        // Trying proxy first
        ws.current = new WebSocket(`ws://${window.location.host}/ws`);

        ws.current.onopen = () => {
            console.log("WebSocket Connected");
        };

        ws.current.onmessage = (event) => {
            const data = JSON.parse(event.data);
            if (data.type === 'progress') {
                if (data.percent) setProgress(data.percent);
                if (data.message) setAnalysisStatus(data.message);
            }
            if (data.type === 'complete') {
                if (!isBatchProcessing.current) {
                    setAnalyzing(null);
                }
                setProgress(0);
                fetchVideos();
            }
            if (data.type === 'render_complete') {
                setCurating(false);
                setCuratedVideo(data.url);
                setViewMode('result');
            }
        };

        ws.current.onerror = (err) => {
            console.error("WS Error", err);
        };
    };

    const fetchVideos = async () => {
        try {
            const res = await api.get('/videos');
            setVideos(res.data);

            // Also fetch stats
            const statsRes = await api.get('/stats');
            if (statsRes.data.total_duration_valid) {
                const total = Math.floor(statsRes.data.total_duration_valid);
                setMaxDuration(total);
                // If current duration is default, maybe clamp it? No, explicit user choice is better.
            }

            setServerStatus('connected');
        } catch (e) {
            console.error(e);
            setServerStatus('error');
        }
    };



    const handleAnalyze = async (filename, skipCleanup = false) => {
        setAnalyzing(filename);
        setAnalysisStatus('Initializing.');
        setProgress(0);
        try {
            // 1. Run Analysis
            await api.post(`/analyze/${filename}`);

            // 2. Fetch Resulting Shots for this file
            try {
                const res = await api.get(`/shots/${filename}`);
                const newShots = res.data;

                if (newShots && newShots.length > 0) {
                    // LIVE UPDATE: Add clips immediately to timeline (Raw View)
                    setTimeline(prev => {
                        // Filter out duplicates if re-analyzing
                        const others = prev.filter(s => s.video_path !== newShots[0].video_path);
                        const merged = [...others, ...newShots];

                        // 3. Chronological Sort (Creation Time -> Start Time)
                        merged.sort((a, b) => {
                            const timeA = a.creation_time || 0;
                            const timeB = b.creation_time || 0;
                            if (timeA !== timeB) return timeA - timeB;
                            if (a.video_path !== b.video_path) return a.video_path.localeCompare(b.video_path);
                            return a.start - b.start;
                        });

                        return merged;
                    });
                }
            } catch (err) {
                console.error("Failed to fetch shots live:", err);
            }

        } catch (e) {
            console.error(e);
        } finally {
            if (!skipCleanup) {
                setAnalyzing(null);
            }
        }
    };

    const handlePreview = (video) => {
        const url = `/api/stream/${video.filename}`;
        setCuratedVideo(url);
        setViewMode('preview');
    };

    // handleCurate is deprecated in Live Mode, replacing with empty or removing usage
    const placeholder = () => { };

    const handleAnalyzeAll = async () => {
        // 1. Identify Target Videos (Scoped to Folder)
        let relevantVideos = videos;
        if (selectedFolder) {
            relevantVideos = videos.filter(v => (v.folder || 'Root') === selectedFolder);
        }

        const unprocessed = relevantVideos.filter(v => v.status === 'unprocessed');
        let targetVideos = unprocessed.length > 0 ? unprocessed : relevantVideos;

        if (targetVideos.length === 0) return;

        console.log(`Starting Batch Analysis for ${selectedFolder || 'All'}. Count: ${targetVideos.length}`);
        isBatchProcessing.current = true;

        // 2. Iterate and Analyze
        for (let i = 0; i < targetVideos.length; i++) {
            const video = targetVideos[i];

            // Immediate UI Feedback before async call
            setAnalyzing(video.filename);
            // setAnalysisStatus(`Analyzing ${i + 1}/${targetVideos.length}`); // User requested removal
            setAnalysisStatus(null); // Allow fallback to filename

            console.log(`Analyzing: ${video.filename}`);
            try {
                await handleAnalyze(video.filename, true); // True = skip cleanup
            } catch (e) {
                console.error(`Batch error on ${video.filename}`, e);
            }

            // Small pause between files
            await new Promise(r => setTimeout(r, 500));
        }

        console.log("Batch Analysis Complete");
        isBatchProcessing.current = false;
        setAnalyzing(null);
    };



    // Group videos by folder
    const groupedVideos = videos.reduce((acc, video) => {
        const folder = video.folder || 'Root';
        if (!acc[folder]) acc[folder] = [];
        acc[folder].push(video);
        return acc;
    }, {});

    const folders = Object.keys(groupedVideos).sort();
    // Default to first folder if available, or none
    const [selectedFolder, setSelectedFolder] = useState('');

    // Auto-select first folder on load
    useEffect(() => {
        if (folders.length > 0 && !selectedFolder) {
            setSelectedFolder(folders[0]);
        }
    }, [folders]);

    // Fetch categorical stats for slider locking
    const [projectStats, setProjectStats] = useState({ total_duration: 60, hero_duration: 30, hook_duration: 10, intro_duration: 10 });

    useEffect(() => {
        if (!selectedFolder) return;
        api.get('/stats', { params: { folder: selectedFolder } })
            .then(res => { if (res.data) setProjectStats(res.data); })
            .catch(err => console.error("Stats fetch failed:", err));

        // Load project config (toggles, duration, etc.) if exists
        api.get('/config', { params: { folder: selectedFolder } })
            .then(res => {
                if (res.data && res.data.toggles) {
                    console.log("Loading saved config for", selectedFolder, res.data);
                    setToggles(prev => ({ ...prev, ...res.data.toggles }));
                    if (res.data.duration) setDuration(res.data.duration);
                    if (res.data.aspect_ratio) setAspectRatio(res.data.aspect_ratio);
                    if (res.data.silence_mode) setSilenceMode(res.data.silence_mode);
                    setConfigLoaded(true);
                }
            })
            .catch(() => {
                // No config exists yet - start fresh (all toggles OFF)
                console.log("No saved config for", selectedFolder, "- starting fresh");
                setConfigLoaded(true);
            });
    }, [selectedFolder]);

    // Dynamic Max Duration based on Exclusive Modes
    // Calculate current visible timeline duration for Live Updates
    const currentTimelineDuration = useMemo(() => {
        return timeline.reduce((acc, s) => acc + (s.end - s.start), 0);
    }, [timeline]);

    // Dynamic Max Duration based on Exclusive Modes
    const derivedMaxDuration = useMemo(() => {
        const stats = projectStats;
        // If Reuse is ON -> Additive -> Use Total
        if (toggles.hook_reuse) return Math.max(stats.total_duration || 0, currentTimelineDuration) || 60;

        // Exclusive Modes Checking (Ignore Sort Toggles)
        if (toggles.highlight_mode) return stats.hero_duration || 30;
        if (toggles.hook_mode) return stats.hook_duration || 10;
        if (toggles.intro_mode) return stats.intro_duration || 15;
        if (toggles.main_mode) return stats.total_duration || 60;

        // Default (Raw View or no filter)
        // Use greater of stats or current timeline (handles live analysis updates)
        return Math.max(stats.total_duration || 0, currentTimelineDuration) || 60;
    }, [toggles, projectStats, currentTimelineDuration]);

    // Auto-clamp duration
    useEffect(() => {
        if (duration > derivedMaxDuration) {
            setDuration(Math.floor(derivedMaxDuration));
        }
    }, [derivedMaxDuration]);

    // Collapsible folders state
    const [collapsed, setCollapsed] = useState({});


    const toggleFolder = (folder) => {
        setCollapsed(prev => ({
            ...prev,
            [folder]: !prev[folder]
        }));
    };



    // Auto-collapse all folders initially
    useEffect(() => {
        const initial = {};
        folders.forEach(f => initial[f] = true);
        setCollapsed(initial);
    }, [folders.length]); // Only reset if folder count changes significantly

    // Timeline state initialized above at line 175.

    // handleCurate deprecated. Live timeline accumulation logic is in handleAnalyze.

    // Auto-regenerate curated timeline when duration or toggles change
    useEffect(() => {
        // Skip if no media available
        if (!selectedFolder && videos.length === 0) return;

        // Skip if all "content" toggles are off (Clear All state)
        // We check if any mode other than 'hook_reuse' is active
        const hasActiveMode = Object.entries(toggles).some(([k, v]) => k !== 'hook_reuse' && v);
        if (!hasActiveMode) return;

        // Debounce to avoid excessive API calls while slider is moving
        const debounceTimer = setTimeout(async () => {
            try {
                console.log(`🔄 Auto-regenerating timeline: ${duration}s, toggles:`, toggles);
                const res = await api.post('/timeline/generate', {
                    folder: selectedFolder || '',
                    duration: duration,
                    style: style,
                    toggles: toggles
                });
                if (res.data && Array.isArray(res.data) && res.data.length > 0) {
                    setTimeline(res.data);
                    const totalDur = res.data.reduce((sum, s) => sum + (s.end - s.start), 0);
                    console.log(`✅ Timeline updated: ${res.data.length} clips, ${Math.round(totalDur)}s`);

                    // IF this was a fresh analysis (timeline empty -> not empty), ensure MAIN is on? 
                    // Actually handleAnalyze does that. Here we just update.
                }
            } catch (err) {
                console.warn("Timeline regeneration skipped:", err.message);
            }
        }, 500); // 500ms debounce

        return () => clearTimeout(debounceTimer);
    }, [duration, toggles, style, silenceMode, beatSyncMode]); // Regenerate when these change

    const handleRenderVideo = async () => {
        setCurating(true);
        setErrorMsg(null);

        try {
            console.log(`Starting Smart Curation via AI... Duration: ${duration}s`);

            let uploadedAudioPath = null;

            // Upload audio file if selected
            if (audioFile) {
                try {
                    console.log(`Uploading audio file: ${audioFile.name}...`);
                    const formData = new FormData();
                    formData.append('file', audioFile);
                    formData.append('folder', selectedFolder || '');

                    const uploadRes = await api.post('/upload/audio', formData, {
                        headers: { 'Content-Type': 'multipart/form-data' }
                    });

                    if (uploadRes.data && uploadRes.data.path) {
                        uploadedAudioPath = uploadRes.data.path;
                        console.log(`Audio uploaded successfully: ${uploadedAudioPath}`);
                    }
                } catch (uploadErr) {
                    console.error("Audio upload failed:", uploadErr);
                    // Fallback to warning but continue without custom audio
                    console.warn('Audio upload failed - video will render without custom audio');
                }
            }

            // Call the Timeline Render Endpoint
            // This renders the EXACT timeline currently in the editor (Manual or AI generated)
            const res = await api.post('/timeline/render', {
                shots: timeline,
                output_filename: `render_${Date.now()}.mp4`,
                silence_mode: silenceMode,
                beat_sync_mode: beatSyncMode,
                crop_fit: cropFit,
                aspect_ratio: aspectRatio,
                audio_path: uploadedAudioPath,
                toggles: toggles
            });

            if (res.data.video_url) {
                // Append timestamp to force browser to reload the video instead of using cache
                setCuratedVideo(`${res.data.video_url}?t=${Date.now()}`);
                setViewMode('result');
            }
            // Refresh timeline strip to show the order that was actually rendered (narrative when Story is on)
            try {
                const genRes = await api.post('/timeline/generate', {
                    folder: selectedFolder,
                    duration: duration,
                    toggles: toggles,
                    min_duration: minDuration,
                    aesthetic_score: aestheticScore
                });
                if (genRes.data && Array.isArray(genRes.data) && genRes.data.length > 0) {
                    setTimeline(genRes.data);
                }
            } catch (_) { /* non-fatal */ }
        } catch (err) {
            console.error(err);
            const detail = err.response?.data?.detail || err.message;
            setErrorMsg(`Curation failed: ${detail}`);
        } finally {
            setCurating(false);
        }
    };

    const handleAutoSort = async () => {
        if (!timeline || timeline.length === 0) {
            console.warn("Cannot optimize: timeline is empty");
            return;
        }
        try {
            setAnalysisStatus('Optimizing flow...');
            const res = await api.post('/timeline/autosort', {
                shots: timeline
            });
            if (res.data && Array.isArray(res.data) && res.data.length > 0) {
                setTimeline(res.data);
                setAnalysisStatus('Flow optimized');
                setTimeout(() => setAnalysisStatus(''), 2000);
            } else {
                console.warn("Autosort returned empty or invalid data");
                setAnalysisStatus('Optimization failed');
            }
        } catch (err) {
            console.error("Auto sort failed", err);
            setAnalysisStatus('Optimization failed');
            setTimeout(() => setAnalysisStatus(''), 3000);
        }
    };

    // Generate curated timeline preview (applies duration trimming and narrative ordering)
    const handleGenerateTimeline = async () => {
        if (!selectedFolder && videos.length === 0) {
            console.warn("No videos to generate timeline from");
            return;
        }
        try {
            setAnalysisStatus('Generating curated timeline...');
            const res = await api.post('/timeline/generate', {
                folder: selectedFolder || '',
                duration: duration,
                style: style,
                toggles: toggles,
                min_duration: minDuration,
                aesthetic_score: aestheticScore
            });
            if (res.data && Array.isArray(res.data) && res.data.length > 0) {
                setTimeline(res.data);
                setAnalysisStatus(`Preview: ${res.data.length} clips, ${Math.round(res.data.reduce((sum, s) => sum + (s.end - s.start), 0))}s total`);
                setTimeout(() => setAnalysisStatus(''), 3000);
            } else {
                setAnalysisStatus('No clips match criteria');
                setTimeout(() => setAnalysisStatus(''), 3000);
            }
        } catch (err) {
            console.error("Timeline generation failed", err);
            setAnalysisStatus('Generation failed');
            setTimeout(() => setAnalysisStatus(''), 3000);
        }
    };

    const handleUpdateTimeline = (newTimeline) => {
        // Force React to detect the change by creating a new array with different reference
        const timelineCopy = [...newTimeline];
        setTimeline(timelineCopy);
    };

    const handleClearTimeline = () => {
        setTimeline([]);
        setToggles(prev => ({
            ...prev,
            story_mode: false,
            hook_mode: false,
            intro_mode: false,
            time_mode: false,
            highlight_mode: false
        }));
    };

    // State for minDuration and aestheticScore (Moved to top level)

    return (
        <div className="flex h-screen w-full bg-zinc-950 overflow-hidden text-zinc-200 font-sans selection:bg-indigo-500/30">
            {/* Sidebar (Project List) */}
            <Sidebar
                activeProject={activeProject}
                onSelectProject={handleSelectProject}
                onDeleteProject={handleDeleteProject}
            />

            {/* Main Content Area */}
            <div className="flex-1 flex flex-col min-w-0 bg-black/20">
                {!activeProject ? (
                    <div className="flex-1 flex flex-col items-center justify-center text-zinc-500 p-8">
                        <div className="w-24 h-24 bg-zinc-900 rounded-2xl flex items-center justify-center mb-6 shadow-2xl shadow-indigo-500/5 rotate-3 border border-zinc-800">
                            <Film className="w-10 h-10 text-zinc-700" />
                        </div>
                        <h2 className="text-xl font-bold text-zinc-300 mb-2">No Project Selected</h2>
                        <p className="max-w-md text-center text-sm mb-8">
                            Select a project from the sidebar or drop a folder path to begin curating your story.
                        </p>
                    </div>
                ) : (
                    <>
                        {/* Editor Header */}
                        <header className="px-6 py-4 flex justify-between items-center border-b border-zinc-900 bg-zinc-950/50 shrink-0 backdrop-blur-sm">
                            <div className="flex items-center gap-4">
                                <h2 className="text-sm font-bold text-zinc-100 flex items-center gap-2">
                                    <span className="w-2 h-2 rounded-full bg-indigo-500 shadow-lg shadow-indigo-500/50"></span>
                                    {activeProject.name}
                                </h2>
                                <span className="text-[10px] bg-zinc-900 text-zinc-500 px-2 py-0.5 rounded border border-zinc-800 font-mono">
                                    {activeProject.source_path}
                                </span>
                            </div>
                            <div className="flex gap-4 items-center">
                                {/* Category Selector (Project Mode) */}
                                <div className="flex bg-zinc-900 px-1 py-1 rounded-lg border border-zinc-800 gap-1 items-center">
                                    {['General', 'Cooking', 'Vlog', 'Action'].map(cat => (
                                        <button
                                            key={cat}
                                            onClick={() => setCategory(cat)}
                                            className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase transition-all
                                                ${category === cat
                                                    ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/20'
                                                    : 'text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800'}
                                            `}
                                        >
                                            {cat}
                                        </button>
                                    ))}
                                </div>
                                {/* Mode Toggles */}
                                <div className="flex bg-zinc-900 px-1 py-1 rounded-lg border border-zinc-800 gap-1 items-center">
                                    <button
                                        onClick={() => setToggles(p => ({ ...p, story_mode: !p.story_mode, time_mode: p.story_mode }))}
                                        className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase transition-all flex items-center gap-1
                                            ${toggles.story_mode ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-500/20' : 'text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800'}
                                        `}
                                    >
                                        <Sparkles className="w-2.5 h-2.5" /> Story
                                    </button>
                                    <div className="w-px h-3 bg-zinc-700/50 mx-0.5" />
                                    {[
                                        { id: 'hook_mode', label: 'Hook', icon: Zap, color: 'text-amber-500' },
                                        { id: 'intro_mode', label: 'Intro', icon: FastForward, color: 'text-emerald-500' },
                                        { id: 'highlight_mode', label: 'Hero', icon: Scissors, color: 'text-rose-500' },
                                    ].map(mode => (
                                        <button
                                            key={mode.id}
                                            onClick={() => setToggles(p => ({ ...p, [mode.id]: !p[mode.id] }))}
                                            className={`px-2 py-0.5 rounded text-[9px] font-bold uppercase transition-all flex items-center gap-1
                                                ${toggles[mode.id] ? 'bg-zinc-800 text-zinc-200' : 'text-zinc-600'}
                                            `}
                                            title={mode.label}
                                        >
                                            <mode.icon className={`w-2.5 h-2.5 ${toggles[mode.id] ? mode.color : 'text-zinc-600'}`} />
                                            {mode.label}
                                        </button>
                                    ))}
                                </div>

                                <div className="w-px h-4 bg-zinc-800" />
                                {/* Server Status */}
                                <div className={`flex items-center gap-2 px-3 py-1 rounded-full text-xs transition-colors ${serverStatus === 'connected' ? 'bg-green-500/10 text-green-500' :
                                    serverStatus === 'failed' ? 'bg-red-500/10 text-red-500' :
                                        'bg-yellow-500/10 text-yellow-500 animate-pulse'
                                    }`}>
                                    <div className={`w-1.5 h-1.5 rounded-full ${serverStatus === 'connected' ? 'bg-green-500' :
                                        serverStatus === 'failed' ? 'bg-red-500' :
                                            'bg-yellow-500'
                                        }`} />
                                    {serverStatus === 'connected' ? 'Engine Ready' : serverStatus === 'failed' ? 'Offline' : 'Connecting...'}
                                </div>
                            </div>
                        </header>

                        {/* Editor Workspace */}
                        <main className="flex-1 flex overflow-hidden">
                            {/* Left: Media Pool */}
                            <aside className="w-80 border-r border-zinc-900 flex flex-col shrink-0 bg-zinc-950/30">
                                <div className="p-4 flex justify-between items-center border-b border-zinc-900/50 bg-zinc-950/50">
                                    <h2 className="text-xs font-bold text-zinc-400 uppercase tracking-widest flex items-center gap-2">
                                        <Film className="w-3.5 h-3.5" /> Media Pool
                                    </h2>
                                    <div className="flex gap-1">
                                        <button
                                            onClick={handleAnalyzeAll}
                                            disabled={analyzing}
                                            className={`text-[10px] px-2 py-1 rounded-full transition font-bold flex items-center gap-1.5 shadow-lg shadow-indigo-500/10 border ${(videos.some(v => v.status === 'unprocessed'))
                                                ? 'bg-indigo-600 text-white border-indigo-500 hover:bg-indigo-500'
                                                : 'bg-zinc-800 text-zinc-400 border-zinc-700 hover:text-zinc-200 hover:bg-zinc-700'
                                                }`}
                                        >
                                            <Play className="w-2.5 h-2.5 fill-current" />
                                            {(videos.some(v => v.status === 'unprocessed')) ? 'Analyze New' : 'Re-Analyze'}
                                        </button>
                                        <button onClick={fetchVideos} className="p-1.5 hover:bg-zinc-900 rounded-md transition" title="Refresh">
                                            <RefreshCw className="w-3.5 h-3.5 text-zinc-400" />
                                        </button>
                                    </div>
                                </div>

                                <div className="flex-1 overflow-y-auto p-4 space-y-3 custom-scrollbar">
                                    {videos.length === 0 ? (
                                        <div className="text-center mt-10 opacity-50">
                                            <p className="text-xs text-zinc-600">No videos found in folder.</p>
                                        </div>
                                    ) : (
                                        videos.map(v => (
                                            <VideoCard
                                                key={v.filename}
                                                video={v}
                                                onAnalyze={handleAnalyze}
                                                onPlay={handlePreview}
                                            />
                                        ))
                                    )}
                                </div>

                                {analyzing && (
                                    <div className="p-4 bg-zinc-900 border-t border-zinc-800">
                                        <div className="flex justify-between text-[10px] mb-1.5 font-medium">
                                            <span className="text-zinc-400 truncate pr-4">{analysisStatus || `Analyzing ${analyzing}`}</span>
                                            <span className="text-indigo-400">{progress}%</span>
                                        </div>
                                        <div className="h-1 bg-zinc-800 rounded-full overflow-hidden">
                                            <div
                                                className="h-full bg-indigo-500 transition-all duration-300"
                                                style={{ width: `${progress}%` }}
                                            />
                                        </div>
                                    </div>
                                )}
                            </aside>

                            {/* Right: Preview & Controls */}
                            <section className="flex-1 flex flex-col bg-zinc-900/10 overflow-hidden relative">
                                {/* Toolbar */}
                                <DirectorControls
                                    toggles={toggles}
                                    setToggles={setToggles}
                                    duration={duration}
                                    setDuration={setDuration}
                                    maxDuration={derivedMaxDuration}
                                    aspectRatio={aspectRatio}
                                    setAspectRatio={setAspectRatio}
                                    threshold={threshold}
                                    setThreshold={setThreshold}
                                    aestheticScore={aestheticScore}
                                    setAestheticScore={setAestheticScore}
                                    category={category}
                                    setCategory={setCategory}
                                />

                                {/* Canvas / Preview Area */}
                                <div className="flex-1 p-8 flex items-center justify-center overflow-hidden">
                                    <div
                                        className="relative flex flex-col items-center justify-center transition-all duration-500 ease-out"
                                        style={{
                                            height: '100%',
                                            maxHeight: '80vh',
                                            aspectRatio: aspectRatio.replace(':', '/'),
                                            width: aspectRatio === '16:9' ? '100%' : 'auto'
                                        }}
                                    >
                                        {/* Background Glow */}
                                        <div className="absolute inset-0 bg-gradient-to-tr from-indigo-500/5 to-purple-500/5 rounded-2xl blur-2xl -z-10" />

                                        <div className="bg-zinc-950/80 backdrop-blur border border-zinc-800/50 w-full h-full rounded-xl shadow-2xl flex items-center justify-center overflow-hidden relative group">
                                            {curating ? (
                                                <div className="text-center">
                                                    <div className="w-10 h-10 border-2 border-indigo-500/30 border-t-indigo-500 rounded-full animate-spin mx-auto mb-3" />
                                                    <p className="text-xs text-zinc-500 font-medium">Rendering...</p>
                                                </div>
                                            ) : curatedVideo ? (
                                                <video
                                                    src={curatedVideo}
                                                    controls autoPlay
                                                    className="w-full h-full object-contain"
                                                />
                                            ) : (
                                                <div className="text-center">
                                                    <button
                                                        onClick={() => handleRenderVideo()}
                                                        disabled={timeline.length === 0}
                                                        className="group relative px-6 py-3 bg-zinc-100 hover:bg-white text-black font-bold text-xs uppercase tracking-widest rounded-lg transition-all shadow-[0_0_20px_rgba(255,255,255,0.1)] hover:shadow-[0_0_30px_rgba(255,255,255,0.2)] hover:scale-105 active:scale-95 disabled:opacity-50 disabled:grayscale disabled:pointer-events-none"
                                                    >
                                                        <span className="relative z-10 flex items-center gap-2">
                                                            <Wand2 className="w-3.5 h-3.5" /> Render Result
                                                        </span>
                                                    </button>
                                                    <p className="mt-4 text-[10px] text-zinc-600 font-medium uppercase tracking-widest">
                                                        {timeline.length} Clips • {Math.round(timeline.reduce((acc, s) => acc + (s.end - s.start), 0))}s Total
                                                    </p>
                                                </div>
                                            )}
                                        </div>
                                    </div>
                                </div>

                                <TimelineEditor
                                    timeline={timeline || []}
                                    onUpdateTimeline={handleUpdateTimeline}
                                    onRender={handleRenderVideo}
                                    onAutoSort={handleAutoSort}
                                    onClose={handleClearTimeline}
                                    maxDuration={duration}
                                    silenceMode={silenceMode}
                                    setSilenceMode={setSilenceMode}
                                    beatSyncMode={beatSyncMode}
                                    setBeatSyncMode={setBeatSyncMode}
                                    cropFit={cropFit}
                                    setCropFit={setCropFit}
                                    audioFile={audioFile}
                                    setAudioFile={setAudioFile}
                                    toggles={toggles}
                                    setToggles={setToggles}
                                />
                            </section>
                        </main>
                    </>
                )}
            </div>
        </div>
    )
}

export default App
