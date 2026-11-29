import React, { useState, useEffect } from 'react';
import { Folder, Plus, Trash2, ChevronRight, HardDrive, Film } from 'lucide-react';
import { motion, AnimatePresence } from 'framer-motion';
import clsx from 'clsx';

export const Sidebar = ({ activeProject, onSelectProject, onDeleteProject }) => {
    const [recents, setRecents] = useState([]);
    const [inputPath, setInputPath] = useState('');
    const [isDragging, setIsDragging] = useState(false);

    // Load recents from localStorage on mount
    useEffect(() => {
        const saved = localStorage.getItem('livc_recent_projects');
        if (saved) {
            setRecents(JSON.parse(saved));
        }
    }, []);

    // Save recents whenever activeProject changes
    useEffect(() => {
        if (activeProject) {
            setRecents(prev => {
                // Remove duplicate if exists, add to top
                const filtered = prev.filter(p => p.path !== activeProject.source_path);
                const updated = [{
                    name: activeProject.name,
                    path: activeProject.source_path,
                    last_opened: new Date().toISOString()
                }, ...filtered].slice(0, 10); // Keep max 10

                localStorage.setItem('livc_recent_projects', JSON.stringify(updated));
                return updated;
            });
        }
    }, [activeProject]);

    const handleManualSubmit = (e) => {
        e.preventDefault();
        if (inputPath.trim()) {
            onSelectProject(inputPath.trim());
            setInputPath('');
        }
    };

    const removeFromRecents = (e, path) => {
        e.stopPropagation();
        const updated = recents.filter(p => p.path !== path);
        setRecents(updated);
        localStorage.setItem('livc_recent_projects', JSON.stringify(updated));
    };

    return (
        <aside className="w-64 bg-zinc-950 border-r border-zinc-900 flex flex-col h-screen select-none">
            {/* Header */}
            <div className="p-4 border-b border-zinc-900 flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
                    <Film className="w-5 h-5 text-white" />
                </div>
                <div>
                    <h1 className="font-bold text-zinc-100 tracking-tight"><small className="mr-1 text-[10px] text-zinc-400">Console</small> LIVC</h1>
                    <p className="text-[10px] text-zinc-500 uppercase tracking-widest font-semibold">Smart Studio</p>
                </div>
            </div>

            {/* Drop / Input Zone */}
            <div className="p-4">
                <form
                    onSubmit={handleManualSubmit}
                    className="relative group"
                    onDragOver={(e) => { e.preventDefault(); setIsDragging(true); }}
                    onDragLeave={() => setIsDragging(false)}
                    onDrop={(e) => {
                        e.preventDefault();
                        setIsDragging(false);
                        const text = e.dataTransfer.getData("text");
                        if (text) {
                            setInputPath(text);
                            // Optional: Auto-submit if it looks like a path
                            // onSelectProject(text.trim());
                        } else {
                            // If it's a file drop, we can't easily get the path in browser
                            // But we can check if files exist
                            if (e.dataTransfer.files.length > 0) {
                                alert("Due to browser security, please Copy & Paste the folder path here.");
                            }
                        }
                    }}
                >
                    <div className={clsx(
                        "border-2 border-dashed rounded-xl p-4 flex flex-col items-center justify-center text-center transition-all duration-300",
                        isDragging ? "border-indigo-500 bg-indigo-500/10 scale-105" : "border-zinc-800 hover:border-zinc-700 bg-zinc-900/50"
                    )}>
                        <div className="w-10 h-10 rounded-full bg-zinc-800 flex items-center justify-center mb-2 group-hover:scale-110 transition-transform">
                            <Plus className={clsx("w-5 h-5", isDragging ? "text-indigo-400" : "text-zinc-400")} />
                        </div>
                        <input
                            type="text"
                            placeholder={isDragging ? "Drop Path Here" : "Paste Folder Path..."}
                            value={inputPath}
                            onChange={(e) => setInputPath(e.target.value)}
                            className="w-full bg-transparent text-center text-xs text-zinc-300 placeholder-zinc-600 focus:outline-none focus:text-indigo-400"
                        />
                    </div>
                </form>
            </div>

            {/* Project List */}
            <div className="flex-1 overflow-y-auto px-2 space-y-1 scrollbar-thin scrollbar-thumb-zinc-800">
                <h3 className="px-3 text-[10px] font-bold text-zinc-600 uppercase tracking-wider mb-2 mt-2">Recent Projects</h3>

                <AnimatePresence>
                    {recents.map((project) => {
                        const isActive = activeProject?.source_path === project.path;

                        return (
                            <motion.div
                                key={project.path}
                                initial={{ opacity: 0, x: -10 }}
                                animate={{ opacity: 1, x: 0 }}
                                exit={{ opacity: 0, height: 0 }}
                                onClick={() => onSelectProject(project.path)}
                                className={clsx(
                                    "group flex items-center justify-between p-3 rounded-lg cursor-pointer transition-all border border-transparent",
                                    isActive
                                        ? "bg-indigo-600/10 border-indigo-500/30 shadow-[0_0_15px_rgba(79,70,229,0.1)]"
                                        : "hover:bg-zinc-900 hover:border-zinc-800"
                                )}
                            >
                                <div className="flex items-center gap-3 overflow-hidden">
                                    <Folder className={clsx("w-4 h-4 flex-shrink-0", isActive ? "text-indigo-400 fill-indigo-400/20" : "text-zinc-500")} />
                                    <div className="flex flex-col min-w-0">
                                        <span className={clsx("text-sm font-medium truncate", isActive ? "text-indigo-100" : "text-zinc-400 group-hover:text-zinc-200")}>
                                            {project.name}
                                        </span>
                                        <span className="text-[10px] text-zinc-600 truncate font-mono">
                                            {project.path.split('\\').pop().split('/').pop()}
                                        </span>
                                    </div>
                                </div>

                                {/* Actions */}
                                <div className="flex items-center gap-1 opacity-0 group-hover:opacity-100 transition-opacity">
                                    {isActive ? (
                                        <div className="w-1.5 h-1.5 rounded-full bg-indigo-500 animate-pulse" />
                                    ) : (
                                        <button
                                            onClick={(e) => removeFromRecents(e, project.path)}
                                            className="p-1.5 hover:bg-red-500/20 rounded-md text-zinc-600 hover:text-red-400 transition"
                                        >
                                            <Trash2 className="w-3.5 h-3.5" />
                                        </button>
                                    )}
                                </div>
                            </motion.div>
                        );
                    })}
                </AnimatePresence>

                {recents.length === 0 && (
                    <div className="px-4 py-8 text-center opacity-50">
                        <p className="text-xs text-zinc-600">No recent projects.</p>
                    </div>
                )}
            </div>

            {/* Footer / Active Status */}
            <div className="p-3 border-t border-zinc-900 bg-zinc-950/50 text-[10px] text-zinc-600 flex justify-between items-center">
                <span className="flex items-center gap-1.5">
                    <HardDrive className="w-3 h-3" />
                    Local Storage
                </span>
                <span>v2.0.0</span>
            </div>
        </aside>
    );
};
