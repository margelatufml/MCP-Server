import { useState } from 'react';
import {
  MessageSquarePlus,
  History,
  Trash2,
  ChevronLeft,
  ChevronRight,
  Info,
  Database,
  BarChart3,
  Code2,
  Workflow,
} from 'lucide-react';

interface Session {
  id: string;
  name: string;
  createdAt: string;
  updatedAt: string;
}

interface SidebarProps {
  sessions: Session[];
  currentSessionId: string;
  onNewSession: () => void;
  onLoadSession: (id: string) => void;
  onDeleteSession: (id: string) => void;
}

export function Sidebar({
  sessions,
  currentSessionId,
  onNewSession,
  onLoadSession,
  onDeleteSession,
}: SidebarProps) {
  const [isCollapsed, setIsCollapsed] = useState(false);
  const [showInfo, setShowInfo] = useState(false);

  const formatDate = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diff = now.getTime() - date.getTime();
    const days = Math.floor(diff / (1000 * 60 * 60 * 24));

    if (days === 0) return 'Today';
    if (days === 1) return 'Yesterday';
    if (days < 7) return `${days} days ago`;
    return date.toLocaleDateString();
  };

  if (isCollapsed) {
    return (
      <div className="w-16 bg-dark-900 border-r border-dark-700 flex flex-col items-center py-4">
        <button
          onClick={() => setIsCollapsed(false)}
          className="p-2 hover:bg-dark-800 rounded-lg transition-colors mb-4"
          title="Expand sidebar"
        >
          <ChevronRight size={20} className="text-gray-400" />
        </button>

        <button
          onClick={onNewSession}
          className="p-3 bg-primary-600 hover:bg-primary-700 rounded-xl transition-colors"
          title="New chat"
        >
          <MessageSquarePlus size={20} className="text-white" />
        </button>

        <div className="flex-1" />

        <button
          onClick={() => setShowInfo(!showInfo)}
          className="p-2 hover:bg-dark-800 rounded-lg transition-colors"
          title="Info"
        >
          <Info size={20} className="text-gray-400" />
        </button>
      </div>
    );
  }

  return (
    <div className="w-72 bg-dark-900 border-r border-dark-700 flex flex-col">
      {/* Header */}
      <div className="p-4 border-b border-dark-700">
        <div className="flex items-center justify-between mb-4">
          <h1 className="text-lg font-semibold text-white flex items-center gap-2">
            <Database size={20} className="text-primary-400" />
            DS Agent
          </h1>
          <button
            onClick={() => setIsCollapsed(true)}
            className="p-1.5 hover:bg-dark-800 rounded transition-colors"
            title="Collapse sidebar"
          >
            <ChevronLeft size={18} className="text-gray-400" />
          </button>
        </div>

        <button
          onClick={onNewSession}
          className="w-full btn btn-primary flex items-center justify-center gap-2"
        >
          <MessageSquarePlus size={18} />
          New Chat
        </button>
      </div>

      {/* Sessions list */}
      <div className="flex-1 overflow-y-auto p-3">
        <div className="flex items-center gap-2 text-xs text-gray-500 uppercase tracking-wider mb-2 px-2">
          <History size={14} />
          Recent Chats
        </div>

        {sessions.length === 0 ? (
          <p className="text-sm text-gray-500 text-center py-4">
            No conversations yet
          </p>
        ) : (
          <div className="space-y-1">
            {sessions.map((session) => (
              <div
                key={session.id}
                className={`group flex items-center gap-2 p-2 rounded-lg cursor-pointer transition-colors ${
                  session.id === currentSessionId
                    ? 'bg-primary-600/20 text-primary-300'
                    : 'hover:bg-dark-800 text-gray-300'
                }`}
                onClick={() => onLoadSession(session.id)}
              >
                <div className="flex-1 min-w-0">
                  <p className="text-sm truncate">{session.name}</p>
                  <p className="text-xs text-gray-500">{formatDate(session.updatedAt)}</p>
                </div>
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    onDeleteSession(session.id);
                  }}
                  className="p-1 opacity-0 group-hover:opacity-100 hover:bg-dark-700 rounded transition-all"
                  title="Delete chat"
                >
                  <Trash2 size={14} className="text-gray-400 hover:text-red-400" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Info panel */}
      {showInfo && (
        <div className="p-4 border-t border-dark-700 bg-dark-800/50">
          <h3 className="text-sm font-medium text-white mb-3">Capabilities</h3>
          <div className="space-y-2 text-xs">
            <div className="flex items-center gap-2 text-gray-400">
              <BarChart3 size={14} className="text-primary-400" />
              <span>Create Vega-Lite visualizations</span>
            </div>
            <div className="flex items-center gap-2 text-gray-400">
              <Code2 size={14} className="text-green-400" />
              <span>Execute Python code</span>
            </div>
            <div className="flex items-center gap-2 text-gray-400">
              <Workflow size={14} className="text-purple-400" />
              <span>ETL & ML pipelines</span>
            </div>
          </div>
        </div>
      )}

      {/* Footer */}
      <div className="p-3 border-t border-dark-700">
        <button
          onClick={() => setShowInfo(!showInfo)}
          className={`w-full flex items-center gap-2 p-2 rounded-lg transition-colors ${
            showInfo ? 'bg-dark-800 text-primary-400' : 'hover:bg-dark-800 text-gray-400'
          }`}
        >
          <Info size={18} />
          <span className="text-sm">About</span>
        </button>
      </div>
    </div>
  );
}
